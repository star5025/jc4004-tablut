# -*- coding: utf-8 -*-
"""League: two players against each other, in both roles, scoring the same way
the course scores its tournament.

Usage
    python tools/league.py A B [--games N] [--budget SEC] [--json FILE] [-v]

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
import importlib.util
import io
import json
import os
import sys
import time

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

FAULT_MARKERS = ('exceeded time limit', 'Illegal move', 'Exception caught')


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


def play_game(mod_a, mod_b, a_is_attacker, seed):
    """One game. Returns a record; the framework's own prints are captured so
    that a 40-game run does not bury the table in per-move output."""
    game = Tablut()
    pa, pb = mod_a.Player(), mod_b.Player()
    attacker, defender = (pa, pb) if a_is_attacker else (pb, pa)

    log = io.StringIO()
    started = time.time()
    with contextlib.redirect_stdout(log):
        game.play(attacker, defender)
    elapsed = time.time() - started

    text = log.getvalue()
    faults = [m for m in FAULT_MARKERS if m in text]

    winner = game.winner                       # 'A', 'D' or None
    if winner is None:
        result = 'draw'
    elif (winner == 'A') == a_is_attacker:
        result = 'a'
    else:
        result = 'b'

    record = {
        'seed': seed,
        'a_role': 'attacker' if a_is_attacker else 'defender',
        'result': result,
        'plies': game.rounds_played,
        'seconds': round(elapsed, 2),
        'faults': faults,
    }
    if faults:
        record['log_tail'] = text.strip().splitlines()[-3:]
    return record


def _won(record, side):
    return record['result'] == side


def summarise(name, side, records):
    """Aggregate one player's records (one per game) into a row of the table."""
    games = len(records)
    wins = sum(1 for r in records if _won(r, side))
    draws = sum(1 for r in records if r['result'] == 'draw')
    losses = games - wins - draws

    as_att = [r for r in records if r['_role'] == 'attacker']
    as_def = [r for r in records if r['_role'] == 'defender']
    faults = sum(len(r['faults']) for r in records)

    return {
        'player': name,
        'points': 2 * wins + draws,
        'wins': wins, 'draws': draws, 'losses': losses,
        'games': games,
        'att_points': 2 * sum(1 for r in as_att if _won(r, side)) + sum(1 for r in as_att if r['result'] == 'draw'),
        'att_games': len(as_att),
        'def_points': 2 * sum(1 for r in as_def if _won(r, side)) + sum(1 for r in as_def if r['result'] == 'draw'),
        'def_games': len(as_def),
        'mean_plies': round(sum(r['plies'] for r in records) / games, 1),
        'mean_seconds': round(sum(r['seconds'] for r in records) / games, 1),
        'faults': faults,
    }


def main():
    ap = argparse.ArgumentParser(description='Two players, both roles, league scoring.')
    ap.add_argument('a', help='player A (module name, versions/ name, or path)')
    ap.add_argument('b', help='player B')
    ap.add_argument('--games', type=int, default=20,
                    help='total games (rounded up to an even number); default 20')
    ap.add_argument('--budget', type=float, default=None,
                    help='per-side clock in seconds; omit to use each player\'s own 60 s')
    ap.add_argument('--json', dest='json_path', default=None,
                    help='also write the full record set to this file')
    ap.add_argument('-v', '--verbose', action='store_true', help='print every game')
    args = ap.parse_args()

    path_a, path_b = resolve(args.a), resolve(args.b)
    name_a = _label(args.a)
    name_b = _label(args.b)
    mod_a, mod_b = load(path_a, 'a'), load(path_b, 'b')
    apply_budget(mod_a, args.budget)
    apply_budget(mod_b, args.budget)
    if args.budget is not None:
        import Tablut as framework
        framework.TIME_BUDGET = float(args.budget)
        print('note: clock reduced to %.1f s per side -- smoke test only, not a fair '
              'comparison (see the module docstring)' % args.budget)

    pairs = (args.games + 1) // 2
    print('A = %s (%s)' % (name_a, path_a))
    print('B = %s (%s)' % (name_b, path_b))
    print('%d games = %d seeds x (A attacks, B attacks)\n' % (2 * pairs, pairs))

    records = []
    started = time.time()
    for seed in range(pairs):
        for a_is_attacker in (True, False):
            rec = play_game(mod_a, mod_b, a_is_attacker, seed)
            rec['_side'] = 'a'
            rec['_role'] = rec['a_role']
            records.append(rec)

            mirror = dict(rec, _side='b',
                          _role='defender' if a_is_attacker else 'attacker')
            records.append(mirror)

            done = len(records) // 2
            print('game %2d/%d  seed %2d  A as %-8s -> %-4s  %5.1fs  %3d plies%s'
                  % (done, 2 * pairs, seed, rec['a_role'], rec['result'],
                     rec['seconds'], rec['plies'],
                     '  FAULT' if rec['faults'] else ''), flush=True)

    a_stats = summarise(name_a, 'a', [r for r in records if r['_side'] == 'a'])
    b_stats = summarise(name_b, 'b', [r for r in records if r['_side'] == 'b'])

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
    faults = a_stats['faults'] + b_stats['faults']
    if faults:
        print('\n%d fault(s): check the log tails in the JSON output' % faults)
    print('\nwall clock %.1f s' % (time.time() - started))

    if args.json_path:
        with open(args.json_path, 'w', encoding='utf-8') as fh:
            json.dump({'a': a_stats, 'b': b_stats,
                       'games': [{k: v for k, v in r.items() if not k.startswith('_')}
                                 for r in records]}, fh, indent=1)
        print('wrote %s' % args.json_path)

    return 0 if a_stats['points'] >= b_stats['points'] else 1


if __name__ == '__main__':
    sys.exit(main())
