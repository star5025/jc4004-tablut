# -*- coding: utf-8 -*-
"""Self-play: one bot plays both attacker and defender in a full game, to eyeball
whether it moves sensibly.

Usage: python tools\\selfplay.py [games] [seconds per side per game]

Games defaults to 1, so a bare run prints a single line; pass a count to get a summary.
The time limit is per side per game, default 20 s; lower it to watch several games quickly.
The same limit configures both the bot's own budget and the referee's clock.
This is a look at the process, not a strength measurement: strength comes from two
different versions playing each other, see league.
"""
import sys
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from Tablut import Tablut
import Tablut as framework
import Team28 as bot


def main():
    games = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    limit = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0

    bot.TIME_LIMIT = limit
    # 【时限同步】裁判独立计时，使用与 bot 相同的每方每局额度。
    framework.TIME_BUDGET = limit
    tally = {'A': 0, 'D': 0, 'draw': 0}

    for i in range(games):
        g = Tablut()
        attacker = bot.Player()
        defender = bot.Player()
        t0 = time.time()
        g.play(attacker, defender)
        el = time.time() - t0

        w = g.winner
        key = w if w in ('A', 'D') else 'draw'
        tally[key] += 1
        name = {'A': 'attacker wins', 'D': 'defender wins', 'draw': 'draw'}[key]
        # Trap: the framework's rounds_played is incremented inside make_move, so it
        # counts individual moves (both sides together), not rounds. A 30-round game
        # therefore reports 60 here. Do not read it as a round count.
        moves = g.rounds_played
        rounds = (moves + 1) // 2
        print('game %d  %-14s  %3d moves / %2d rounds  %5.1fs'
              % (i + 1, name, moves, rounds, el), flush=True)

    if games > 1:
        print('\nsummary  %s' % tally)


if __name__ == '__main__':
    main()
