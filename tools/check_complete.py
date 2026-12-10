# -*- coding: utf-8 -*-
"""Completeness check: enumerate every (from, to) pair and compare the set the
framework accepts with the set gen_moves produces.

Division of labour with verify_rules:
  verify_rules    proves "every move we emit is accepted"  -- catches illegal moves (a loss)
  check_complete  proves "every move the framework allows, we also generate"
                  -- catches missed moves (not a loss, but the search loses a branch)

Run both. A missed move is a silent strength loss and only this script finds it.

Usage: python tools\\check_complete.py [positions]   (default 3; slower as it grows)
The target is Team28.py in the project root, i.e. the build output, not an older version.
"""
import copy, random, sys, os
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

def run(positions=3):
    random.seed(7)
    bad = 0
    for p in range(positions):
        g = Tablut()
        side = bot.ATTACKER
        for _ in range(random.randint(0, 25)):
            moves = bot.gen_moves(bot.board_to_state(g.board), side)
            if not moves:
                break
            mv = random.choice(moves)
            g.make_move(side == 'A', bot.state_to_move(mv))
            side = bot._other(side)
            if bot.KING not in bot.board_to_state(g.board):
                break

        state = bot.board_to_state(g.board)
        mine = set(bot.gen_moves(state, side))
        theirs = legal_by_framework(g.board, side)
        if mine != theirs:
            bad += 1
            print("[DIFF] position %d: %d extra, %d missing"
                  % (p, len(mine - theirs), len(theirs - mine)))
            for mv in list(mine - theirs)[:3]:
                print("   we call it legal:", bot.state_to_move(mv))
            for mv in list(theirs - mine)[:3]:
                print("   we missed:", bot.state_to_move(mv))
        else:
            print("[ok] position %d: %d legal moves" % (p, len(mine)))
    return bad

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    sys.exit(0 if run(n) == 0 else 1)
