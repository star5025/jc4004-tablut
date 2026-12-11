# -*- coding: utf-8 -*-
"""Completeness check: enumerate every (from, to) pair and compare the set the
framework accepts with the set gen_moves produces.

Division of labour with verify_rules:
  verify_rules    proves "every move we emit is accepted"  -- catches illegal moves (a loss)
  check_complete  proves "every move the framework allows, we also generate"
                  -- catches missed moves (not a loss, but the search loses a branch)

Run both. A missed move is a silent strength loss and only this script finds it.

Usage: python tools/check_complete.py [positions] [--seed 7] [--max-plies 25]
The default is 3 positions. A private RNG produces distinct reproducible boards,
alternating the side under test. Larger counts take longer to enumerate.
The target is Team28.py in the project root, i.e. the build output, not an older version.
"""
import argparse
import contextlib
import copy
import hashlib
import io
import os
import random
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from Tablut import Tablut
import Team28 as bot

def legal_by_framework(base_board, side):
    """Return the set of moves the framework accepts, by trying every pair through make_move."""
    out = set()
    g = Tablut()
    for i in range(81):
        for j in range(81):
            if i == j:
                continue
            g.board = copy.deepcopy(base_board)
            mv = [[i // 9, i % 9], [j // 9, j % 9]]
            if g.make_move(side == 'A', mv):
                out.add((i, j))
    return out

def sample_positions(count, seed=7, max_plies=25):
    """Generate distinct ongoing positions through legal play from the official start."""
    if count < 1 or max_plies < 1:
        raise ValueError('positions and max_plies must both be positive')
    # 裁判会重置全局随机数。局部 Random 保证每次取样不同，并允许用 seed 复现。
    rng = random.Random(seed)
    samples = []
    seen = set()
    for _ in range(count * 100):
        g = Tablut()
        g.past_positions = [g.compute_zobrist_hash(True)]
        side = bot.ATTACKER
        # 偶数步轮到攻方，奇数步轮到守方，交替保证两方都得到检查。
        plies = rng.randrange(len(samples) % 2, max_plies + 1, 2)
        finished = False
        for _ in range(plies):
            moves = bot.gen_moves(bot.board_to_state(g.board), side)
            if not moves:
                finished = True
                break
            mv = rng.choice(moves)
            if not g.make_move(side == 'A', bot.state_to_move(mv)):
                raise AssertionError('Move generator produced an illegal setup move: %r' % (mv,))
            side = bot._other(side)
            # 不从已经获胜、无着法或重复判和后的局面继续走棋。
            with contextlib.redirect_stdout(io.StringIO()):
                finished = g.check_if_game_over(side == 'A')
            if finished:
                break
        state = bot.board_to_state(g.board)
        if finished or state in seen:
            continue
        seen.add(state)
        samples.append((state, side, plies))
        if len(samples) == count:
            return samples
    raise RuntimeError('Could not generate enough distinct positions; increase --max-plies')


def run(positions=3, seed=7, max_plies=25):
    samples = sample_positions(positions, seed, max_plies)
    print('positions=%d seed=%d max_plies=%d (plies count both sides)' %
          (positions, seed, max_plies))
    bad = 0
    for p, (state, side, plies) in enumerate(samples):
        board = [list(state[row:row + 9]) for row in range(0, 81, 9)]
        board_id = hashlib.sha256(''.join(state).encode('ascii')).hexdigest()[:10]
        mine = set(bot.gen_moves(state, side))
        theirs = legal_by_framework(board, side)
        if mine != theirs:
            bad += 1
            print('[DIFF] position %d side=%s plies=%d board=%s: %d extra, %d missing'
                  % (p, side, plies, board_id, len(mine - theirs), len(theirs - mine)))
            for row in board:
                print(' '.join(row))
            for mv in list(mine - theirs)[:3]:
                print("   we call it legal:", bot.state_to_move(mv))
            for mv in list(theirs - mine)[:3]:
                print("   we missed:", bot.state_to_move(mv))
        else:
            print('[ok] position %d side=%s plies=%d board=%s: %d legal moves'
                  % (p, side, plies, board_id, len(mine)))
    return bad

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('positions', type=int, nargs='?', default=3)
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--max-plies', type=int, default=25)
    args = parser.parse_args()
    if args.positions < 1 or args.max_plies < 1:
        parser.error('positions and max-plies must both be positive')
    sys.exit(0 if run(args.positions, args.seed, args.max_plies) == 0 else 1)
