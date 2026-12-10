# -*- coding: utf-8 -*-
"""Self-check: our bot plays whole games against a random bot; wins, time and timeouts.

Usage: python tools\\play_test.py [games]
"""
import random
import sys
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from Tablut import Tablut
import Team28 as bot


class RandomPlayer:
    def __init__(self, seed=1):
        self.rnd = random.Random(seed)

    def play_attacker(self, board):
        return self._pick(board, bot.ATTACKER)

    def play_defender(self, board):
        return self._pick(board, bot.DEFENDER)

    def _pick(self, board, side):
        st = tuple(ch for row in board for ch in row)
        moves = bot.gen_moves(st, side)
        if not moves:
            return [[0, 0], [0, 0]]
        return bot.state_to_move(moves[self.rnd.randrange(len(moves))])


def one_game(bot_is_attacker, seed):
    g = Tablut()
    me = bot.Player()
    opp = RandomPlayer(seed)
    a, d = (me, opp) if bot_is_attacker else (opp, me)
    t0 = time.time()
    g.play(a, d)
    elapsed = time.time() - t0
    w = g.winner
    if w is None:
        result = 'draw'
    else:
        result = 'win' if (w == 'A') == bot_is_attacker else 'loss'
    return result, elapsed, g.rounds_played


if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    stats = {'win': 0, 'loss': 0, 'draw': 0}
    worst = 0.0
    for i in range(n):
        as_att = (i % 2 == 0)
        r, el, moves = one_game(as_att, 100 + i)
        stats[r] += 1
        worst = max(worst, el)
        print('game %2d  as %-8s -> %-4s  %5.1fs  %d moves'
              % (i + 1, 'attacker' if as_att else 'defender', r, el, moves))
    print(stats, 'slowest game %.1fs' % worst)
