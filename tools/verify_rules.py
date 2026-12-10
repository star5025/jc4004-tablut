# -*- coding: utf-8 -*-
"""Rule cross-check plus hash verification.

For every position it compares three things between Team28 and the Tablut framework:
  1. does the framework accept the move we generate
  2. does the board come out square for square identical
  3. does the incremental Zobrist hash equal a full recomputation (guards against a
     silent transposition-table error)

Any difference means an illegal move or a loss in the real match.

Usage: python tools\\verify_rules.py [games] [plies per game]
"""
import random
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))       # the parent holds Tablut.py and Team28.py

from Tablut import Tablut
import Team28 as bot


def flat(board):
    return tuple(ch for row in board for ch in row)


def board_str(state):
    return '\n'.join(' '.join(state[r * 9 + c] for c in range(9)) for r in range(9))


def check(state, side, mv, game):
    """Return None when everything agrees, otherwise a description of the difference."""
    if not game.make_move(side == bot.ATTACKER, bot.state_to_move(mv)):
        return 'framework rejects it, we call it legal'

    ns, alive = bot.apply_move(state, mv, side)
    if flat(game.board) != ns:
        return 'resulting position differs'

    ki = state.index(bot.KING) if bot.KING in state else -1
    na = state.count(bot.ATTACKER)
    nd = state.count(bot.DEFENDER)
    h = bot.zobrist_of(state, side)
    ns2, nki, nna, nnd, nh = bot.apply_move_full(state, mv, side, ki, na, nd, h)

    if ns2 != ns:
        return 'apply_move and apply_move_full disagree'
    if alive != (nki >= 0):
        return 'king_alive disagrees with king_index'
    if nna != ns.count(bot.ATTACKER):
        return 'attacker count differs'
    if nnd != ns.count(bot.DEFENDER):
        return 'defender count differs'
    if nh != bot.zobrist_of(ns, bot._other(side)):
        return 'incremental hash differs from recomputation'
    return None


def run(trials=200, plies=60, seed=7):
    rnd = random.Random(seed)
    bad = 0
    for t in range(trials):
        game = Tablut()
        state = flat(game.board)
        side = bot.ATTACKER
        for _ in range(plies):
            moves = bot.gen_moves(state, side)
            if not moves:
                break
            mv = moves[rnd.randrange(len(moves))]
            err = check(state, side, mv, game)
            if err:
                bad += 1
                print('[MISMATCH] %s  side=%s mv=%s'
                      % (err, side, bot.state_to_move(mv)))
                print(board_str(state))
                return bad
            state, _ = bot.apply_move(state, mv, side)
            if bot.KING not in state or bot.king_on_edge(state):
                break
            side = bot._other(side)
    return bad


if __name__ == '__main__':
    trials = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    plies = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    bad = run(trials, plies)
    print('%d games x %d plies, %d differences' % (trials, plies, bad))
    sys.exit(0 if bad == 0 else 1)
