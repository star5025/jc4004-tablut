# -*- coding: utf-8 -*-
"""League: two players against each other, in both roles, scoring the same way
the course scores its tournament.

Usage
    python tools/league.py A B [--games N] [--seed 0] [--opening-plies 4]
                              [--budget SEC] [--json FILE] [-v]

Player specs
    Team28                       module in the project root
    v0.1-2026-12-05              file under versions/
    versions/v0.1-2026-12-05.py  an explicit path

Scoring matches the assignment: a win is 2 points, a draw 1, a loss 0. Tablut is
asymmetric, so every seed plays two games with the roles swapped -- a player that
only looks good as the attacker is not actually good.

`--budget` is off by default, which means both players use their own 60-second
game clock. Lowering it is a smoke-test convenience and is *not* fair: v0.1
divides the remaining time by a fixed 14 moves while v1.0 divides by the moves
it expects to have left, so shrinking the clock changes the two very differently.
"""
import argparse
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import math
import os
import random
import sys
import tempfile
import time
from datetime import datetime, timezone

# A 40-game run takes tens of minutes; without this the pipes buffer everything
# and the run looks hung.
try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from Tablut import Tablut  # noqa: E402  (needs ROOT on the path first)
import Tablut as framework
import Team28 as rules  # legal opening moves, checked by the official referee

def file_hash(path):
    with open(path, 'rb') as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def player_metadata(path, module):
    """Describe the loaded version and effective settings after budget overrides."""
    settings = ('TIME_LIMIT', 'SAFETY', 'MAX_DEPTH', 'NODE_LIMIT', 'TT_LIMIT', 'WIN')
    return {
        'path': os.path.abspath(path),
        'sha256': file_hash(path),
        'version': getattr(module, 'VERSION', None),
        'settings': {key: getattr(module, key, None) for key in settings},
        'weights': {key: value for key, value in vars(module).items() if key.startswith('W_')},
    }


def _label(spec):
    """Short display name for a player spec ("versions/v0.1-2026-12-05.py" -> "v0.1-2026-12-05")."""
    base = os.path.basename(spec.rstrip(os.sep))
    return base[:-3] if base.endswith('.py') else base


def resolve(spec):
    """Turn a player spec into a file path."""
    candidates = []
    if os.sep in spec or spec.endswith('.py'):
        candidates.append(spec if os.path.isabs(spec) else os.path.join(ROOT, spec))
    else:
        candidates.append(os.path.join(ROOT, spec + '.py'))
        candidates.append(os.path.join(ROOT, 'versions', spec + '.py'))
    for path in candidates:
        if os.path.exists(path):
            return path
    raise SystemExit('cannot find player %r (tried %s)' % (spec, ', '.join(candidates)))


def load(path, alias):
    """Import a player file under a private module name, so two files that both
    define `Player` never collide."""
    name = 'league_%s' % alias
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    for attr in ('Player', 'ATTACKER', 'DEFENDER'):
        if not hasattr(module, attr):
            raise SystemExit('%s does not define %s' % (path, attr))
    return module


def apply_budget(module, seconds):
    """Shrink a player's own clock, keeping its safety reserve proportional."""
    if seconds is None or not hasattr(module, 'TIME_LIMIT'):
        return
    module.TIME_LIMIT = float(seconds)
    if hasattr(module, 'SAFETY'):
        module.SAFETY = max(0.25, 0.1 * float(seconds))


def generate_opening(seed, plies=4, used_boards=None):
    """Generate an ongoing legal opening with a local, reproducible RNG."""
    if plies < 0 or plies % 2:
        raise ValueError('opening plies must be a nonnegative even number')
    rng = random.Random(seed)
    for _ in range(100):
        game = Tablut()
        game.past_positions = [game.compute_zobrist_hash(True)]
        opening = []
        for ply in range(plies):
            side = 'A' if ply % 2 == 0 else 'D'
            state = rules.board_to_state(game.board)
            moves = rules.gen_moves(state, side)
            if not moves:
                break
            move = rules.state_to_move(rng.choice(moves))
            if not game.make_move(side == 'A', move):
                raise AssertionError('Illegal generated opening move')
            opening.append(move)
            with contextlib.redirect_stdout(io.StringIO()):
                finished = game.check_if_game_over(side == 'D')
            if finished:
                break
        else:
            state = rules.board_to_state(game.board)
            if plies and used_boards is not None and state in used_boards:
                continue
            if used_boards is not None:
                used_boards.add(state)
            return opening
    raise RuntimeError('Could not generate a distinct nonterminal opening; reduce --opening-plies')


class RecordedPlayer:
    """Play a scripted prefix, then delegate to the bot and record its attempts."""

    def __init__(self, player, game, opening, turns):
        self.player = player
        self.game = game
        self.opening = opening
        self.turns = turns

    def _play(self, board, side):
        ply = self.game.rounds_played
        source = 'opening' if ply < len(self.opening) else 'bot'
        turn = {'ply': ply + 1, 'side': side, 'source': source}
        self.turns.append(turn)
        errors = io.StringIO()
        before = getattr(self.player, 'search_errors', None)
        started = time.perf_counter()
        try:
            with contextlib.redirect_stderr(errors):
                if source == 'opening':
                    move = copy.deepcopy(self.opening[ply])
                elif side == 'A':
                    move = self.player.play_attacker(board)
                else:
                    move = self.player.play_defender(board)
            turn['move'] = copy.deepcopy(move)
            try:
                json.dumps(turn['move'], allow_nan=False)
            except (TypeError, ValueError):
                turn['move_repr'] = repr(move)
                turn['move'] = None
            return move
        except Exception as error:
            turn['error'] = '%s: %s' % (type(error).__name__, error)
            raise
        finally:
            diagnostics = errors.getvalue()
            after = getattr(self.player, 'search_errors', None)
            observed = diagnostics.count('[Tablut] search failed')
            tracked = isinstance(before, int) and isinstance(after, int)
            counter_delta = (after - before if after >= before else after) if tracked else 0
            turn['search_fallbacks'] = max(counter_delta, observed) if source == 'bot' else 0
            turn['fallback_tracking_complete'] = tracked or source == 'opening'
            if diagnostics:
                turn['stderr'] = diagnostics
                sys.stderr.write(diagnostics)
            turn['seconds'] = time.perf_counter() - started

    def play_attacker(self, board):
        return self._play(board, 'A')

    def play_defender(self, board):
        return self._play(board, 'D')


def play_game(mod_a, mod_b, a_is_attacker, seed, opening=None, opening_plies=4):
    """One game. Returns a record; the framework's own prints are captured so
    that a 40-game run does not bury the table in per-move output."""
    if opening is None:
        opening = generate_opening(seed, opening_plies)
    game = Tablut()
    pa, pb = mod_a.Player(), mod_b.Player()
    turns = []
    wrapped_a = RecordedPlayer(pa, game, opening, turns)
    wrapped_b = RecordedPlayer(pb, game, opening, turns)
    attacker, defender = (wrapped_a, wrapped_b) if a_is_attacker else (wrapped_b, wrapped_a)

    log = io.StringIO()
    errors = io.StringIO()
    started = time.perf_counter()
    referee_error = None
    # 从初始布局执行全部预走，裁判的重复历史连续保留，不在中途调用 play 重置它。
    with contextlib.redirect_stdout(log), contextlib.redirect_stderr(errors):
        try:
            game.play(attacker, defender)
        except Exception as error:
            # 裁判无法处理的返回格式等也要保存记录；该局标为 error，避免编造胜负。
            referee_error = '%s: %s' % (type(error).__name__, error)
    elapsed = time.perf_counter() - started

    text = log.getvalue()
    faults = []
    players = {}
    for label, role in (('a', 'attacker' if a_is_attacker else 'defender'),
                        ('b', 'defender' if a_is_attacker else 'attacker')):
        side = 'A' if role == 'attacker' else 'D'
        own_turns = [turn for turn in turns if turn['side'] == side]
        bot_turns = [turn for turn in own_turns if turn['source'] == 'bot']
        word = 'Attackers' if side == 'A' else 'Defenders'
        messages = {
            '%s exceeded time limit!' % word: 'timeout',
            'Illegal move by %s!' % word: 'illegal_move',
            'Exception caught for %s!' % word: 'exception',
        }
        own_faults = []
        for line in text.splitlines():
            if line in messages:
                fault = {'player': label, 'role': role, 'kind': messages[line],
                         'ply': turns[-1]['ply'], 'message': line}
                own_faults.append(fault)
                faults.append(fault)
        players[label] = {
            'role': role,
            # 各自回调内的实测时间含预走返回、记录和诊断开销，裁判的判罚独立生效。
            'seconds': sum(turn['seconds'] for turn in own_turns),
            'bot_seconds': sum(turn['seconds'] for turn in bot_turns),
            'opening_seconds': sum(turn['seconds'] for turn in own_turns if turn['source'] == 'opening'),
            'bot_moves': len(bot_turns),
            'opening_moves': len(own_turns) - len(bot_turns),
            'search_fallbacks': sum(turn['search_fallbacks'] for turn in bot_turns),
            'fallback_tracking_complete': all(turn['fallback_tracking_complete'] for turn in bot_turns),
            'faults': own_faults,
        }

    winner = game.winner                       # 'A', 'D' or None
    if referee_error is not None:
        result = 'error'
    elif winner is None:
        result = 'draw'
    elif (winner == 'A') == a_is_attacker:
        result = 'a'
    else:
        result = 'b'

    record = {
        'seed': seed,
        'opening_plies': len(opening),
        'opening': copy.deepcopy(opening),
        'moves': turns,
        'players': players,
        'a_role': 'attacker' if a_is_attacker else 'defender',
        'result': result,
        'plies': game.rounds_played,
        'seconds': round(elapsed, 2),
        'faults': faults,
        'search_fallbacks': sum(stats['search_fallbacks'] for stats in players.values()),
    }
    if referee_error is not None:
        record['referee_error'] = referee_error
    if faults:
        record['log_tail'] = text.strip().splitlines()[-3:]
    if errors.getvalue():
        record['stderr'] = errors.getvalue()
    return record


def _won(record, side):
    return record['result'] == side


def summarise(name, side, records):
    """Aggregate one player's records (one per game) into a row of the table."""
    games = len(records)
    wins = sum(1 for r in records if _won(r, side))
    draws = sum(1 for r in records if r['result'] == 'draw')
    errors = sum(1 for r in records if r['result'] == 'error')
    losses = games - wins - draws - errors

    as_att = [r for r in records if r['players'][side]['role'] == 'attacker']
    as_def = [r for r in records if r['players'][side]['role'] == 'defender']
    own = [r['players'][side] for r in records]
    faults = [fault for stats in own for fault in stats['faults']]
    own_times = [stats['seconds'] for stats in own]
    move_counts = sorted(stats['bot_moves'] for stats in own)

    return {
        'player': name,
        'points': 2 * wins + draws,
        'wins': wins, 'draws': draws, 'losses': losses,
        'games': games,
        'errors': errors,
        'att_points': 2 * sum(1 for r in as_att if _won(r, side)) + sum(1 for r in as_att if r['result'] == 'draw'),
        'att_games': len(as_att),
        'def_points': 2 * sum(1 for r in as_def if _won(r, side)) + sum(1 for r in as_def if r['result'] == 'draw'),
        'def_games': len(as_def),
        'mean_plies': round(sum(r['plies'] for r in records) / games, 1),
        'mean_seconds': round(sum(r['seconds'] for r in records) / games, 1),
        'faults': len(faults),
        'timeouts': sum(fault['kind'] == 'timeout' for fault in faults),
        'illegal_moves': sum(fault['kind'] == 'illegal_move' for fault in faults),
        'exceptions': sum(fault['kind'] == 'exception' for fault in faults),
        'search_fallbacks': sum(stats['search_fallbacks'] for stats in own),
        'fallback_tracking_complete': all(stats['fallback_tracking_complete'] for stats in own),
        'mean_own_seconds': sum(own_times) / games,
        'max_own_seconds': max(own_times),
        'total_own_seconds': sum(own_times),
        'mean_bot_moves': sum(move_counts) / games,
        'max_bot_moves': max(move_counts),
        'p90_bot_moves': move_counts[math.ceil(0.9 * games) - 1],
    }


def write_results(path, metadata, records, name_a, name_b):
    """Atomically checkpoint completed games after each match."""
    report = {'schema_version': 2, 'experiment': metadata,
              'completed_games': len(records),
              'updated_utc': datetime.now(timezone.utc).isoformat(),
              'a': summarise(name_a, 'a', records), 'b': summarise(name_b, 'b', records),
              'games': records}
    destination = os.path.abspath(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         dir=os.path.dirname(destination), delete=False) as stream:
            temporary = stream.name
            # 异常返回对象也应留下可读证据，避免 JSON 导出覆盖原始故障。
            json.dump(report, stream, indent=2, ensure_ascii=False, default=repr, allow_nan=False)
        os.replace(temporary, destination)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.remove(temporary)


def main():
    ap = argparse.ArgumentParser(description='Two players, both roles, league scoring.')
    ap.add_argument('a', help='player A (module name, versions/ name, or path)')
    ap.add_argument('b', help='player B')
    ap.add_argument('--games', type=int, default=20,
                    help='total games (rounded up to an even number); default 20')
    ap.add_argument('--budget', type=float, default=None,
                    help='per-side clock in seconds; omit to use each player\'s own 60 s')
    ap.add_argument('--seed', type=int, default=0,
                    help='first opening seed; incremented for each pair, default 0')
    ap.add_argument('--opening-plies', type=int, default=4,
                    help='random setup moves, both sides combined; even, default 4; 0 for standard start')
    ap.add_argument('--json', dest='json_path', default=None,
                    help='also write the full record set to this file')
    ap.add_argument('-v', '--verbose', action='store_true', help='print every game')
    args = ap.parse_args()
    if args.games < 1:
        ap.error('--games must be positive')
    if args.opening_plies < 0 or args.opening_plies % 2:
        ap.error('--opening-plies must be a nonnegative even number')
    if args.budget is not None and (not math.isfinite(args.budget) or args.budget <= 0):
        ap.error('--budget must be finite and positive')

    path_a, path_b = resolve(args.a), resolve(args.b)
    name_a = _label(args.a)
    name_b = _label(args.b)
    mod_a, mod_b = load(path_a, 'a'), load(path_b, 'b')
    apply_budget(mod_a, args.budget)
    apply_budget(mod_b, args.budget)
    # 每次运行明确设置裁判限额，避免同一进程前一次短时测试留下全局值。
    framework.TIME_BUDGET = float(args.budget) if args.budget is not None else 60.0
    if args.budget is not None:
        print('note: clock reduced to %.1f s per side -- smoke test only, not a fair '
              'comparison (see the module docstring)' % args.budget)

    pairs = (args.games + 1) // 2
    metadata = {
        'started_utc': datetime.now(timezone.utc).isoformat(),
        'python': sys.version,
        'python_executable': sys.executable,
        # 使用轻量系统信息，避免 Windows 的 platform.platform() 触发 WMI 依赖。
        'platform': sys.platform,
        'windows_version': list(sys.getwindowsversion()[:3]) if sys.platform == 'win32' else None,
        'processor': os.environ.get('PROCESSOR_IDENTIFIER'),
        'requested_games': args.games,
        'scheduled_games': 2 * pairs,
        'seed': args.seed,
        'opening_plies': args.opening_plies,
        'referee_budget': framework.TIME_BUDGET,
        'budget_override': args.budget,
        'referee_sha256': file_hash(framework.__file__),
        'league_sha256': file_hash(__file__),
        'opening_rules_sha256': file_hash(rules.__file__),
        'players': {'a': player_metadata(path_a, mod_a), 'b': player_metadata(path_b, mod_b)},
    }
    print('A = %s (%s)' % (name_a, path_a))
    print('B = %s (%s)' % (name_b, path_b))
    print('%d games = %d seeds x (A attacks, B attacks); opening=%d plies\n'
          % (2 * pairs, pairs, args.opening_plies))

    records = []
    started = time.time()
    used_boards = set()
    for seed in range(args.seed, args.seed + pairs):
        opening = generate_opening(seed, args.opening_plies, used_boards)
        for a_is_attacker in (True, False):
            rec = play_game(mod_a, mod_b, a_is_attacker, seed, opening=opening)
            records.append(rec)
            if args.json_path:
                write_results(args.json_path, metadata, records, name_a, name_b)
            done = len(records)
            print('game %2d/%d  seed %2d  A as %-8s -> %-4s  %5.1fs  %3d plies%s'
                  % (done, 2 * pairs, seed, rec['a_role'], rec['result'],
                     rec['seconds'], rec['plies'],
                     '  FAULT' if rec['faults'] else ''), flush=True)
            if args.verbose:
                print('  own seconds A=%.3f B=%.3f; search fallbacks A=%d B=%d'
                      % (rec['players']['a']['seconds'], rec['players']['b']['seconds'],
                         rec['players']['a']['search_fallbacks'], rec['players']['b']['search_fallbacks']))
                if rec.get('stderr'):
                    print(rec['stderr'].rstrip())

    a_stats = summarise(name_a, 'a', records)
    b_stats = summarise(name_b, 'b', records)

    header = ('%-22s %6s %4s %4s %4s %9s %9s %7s %7s'
              % ('player', 'points', 'W', 'D', 'L', 'as ATK', 'as DEF',
                 'plies', 'sec/game'))
    print('\n' + header)
    print('-' * len(header))
    for s in (a_stats, b_stats):
        print('%-22s %6d %4d %4d %4d %9s %9s %7.1f %7.1f'
              % (s['player'], s['points'], s['wins'], s['draws'], s['losses'],
                 '%d/%d' % (s['att_points'], 2 * s['att_games']),
                 '%d/%d' % (s['def_points'], 2 * s['def_games']),
                 s['mean_plies'], s['mean_seconds']))
        print('  own sec mean/max %.3f/%.3f; bot moves mean/p90/max %.1f/%d/%d; '
              'timeouts=%d illegal=%d exceptions=%d fallbacks=%d%s errors=%d'
              % (s['mean_own_seconds'], s['max_own_seconds'], s['mean_bot_moves'],
                 s['p90_bot_moves'], s['max_bot_moves'], s['timeouts'], s['illegal_moves'],
                 s['exceptions'], s['search_fallbacks'],
                 '' if s['fallback_tracking_complete'] else ' (observed only; tracking incomplete)',
                 s['errors']))
    faults = a_stats['faults'] + b_stats['faults']
    if faults:
        print('\n%d referee-reported fault(s), attributed once to the responsible player' % faults)
    print('\nwall clock %.1f s' % (time.time() - started))

    if args.json_path:
        print('wrote %s' % args.json_path)

    if any(record['result'] == 'error' for record in records):
        return 2
    return 0 if a_stats['points'] >= b_stats['points'] else 1


if __name__ == '__main__':
    sys.exit(main())
