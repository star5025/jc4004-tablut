# -*- coding: utf-8 -*-
"""Speed benchmark: how deep the search reaches under a fixed budget, and nodes per second.

Usage: python tools\\bench.py [budget seconds] [positions]
"""
import sys
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from Tablut import Tablut
import Team28 as bot


def positions():
    g = Tablut()
    base = tuple(ch for row in g.board for ch in row)
    out = []
    # opening plus a few positions after some moves, so we do not benchmark a single shape
    cur = base
    side = bot.ATTACKER
    for k in range(6):
        out.append((cur, side))
        moves = bot.gen_moves(cur, side)
        if not moves:
            break
        cur = bot.apply_move(cur, moves[k % len(moves)], side)[0]
        side = bot._other(side)
    return out


def main():
    budget = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
    reps = int(sys.argv[2]) if len(sys.argv) > 2 else 3

    total_nodes = 0
    total_time = 0.0
    depths = []

    for state, side in positions():
        ki = state.index(bot.KING) if bot.KING in state else -1
        na = state.count(bot.ATTACKER)
        nd = state.count(bot.DEFENDER)
        h = bot.zobrist_of(state, side)
        for _ in range(reps):
            s = bot.Searcher()
            t0 = time.time()
            mv, d = s.search(state, side, ki, na, nd, h, budget, frozenset([h]))
            el = time.time() - t0
            total_nodes += s.nodes
            total_time += el
            depths.append(d)
            if mv is None:
                print('!! search returned no move')

    print('budget %.2fs   runs %d' % (budget, len(depths)))
    print('mean depth %.1f   min %d   max %d'
          % (sum(depths) / len(depths), min(depths), max(depths)))
    print('nodes %d   time %.2fs' % (total_nodes, total_time))
    print('node rate %.0f /s' % (total_nodes / total_time if total_time else 0))


if __name__ == '__main__':
    main()
