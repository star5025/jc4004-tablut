"""Regression checks: cached move hints must not override repetition history.

Run: python tools/test_search_history.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Team28 as bot
from Tablut import Tablut


class SearchHistoryTests(unittest.TestCase):
    def setUp(self):
        self.state = bot.board_to_state(Tablut().board)
        self.side = bot.ATTACKER
        self.ki = self.state.index(bot.KING)
        self.na = self.state.count(bot.ATTACKER)
        self.nd = self.state.count(bot.DEFENDER)
        self.h = bot.zobrist_of(self.state, self.side)
        self.children = {
            bot.apply_move_full(self.state, mv, self.side, self.ki,
                                self.na, self.nd, self.h)[-1]
            for mv in bot.gen_moves(self.state, self.side)
        }

    def score(self, searcher, history=(), path=(), ply=0):
        # Fixed depth, no timing noise: compare search values rather than game wins.
        searcher.deadline = float('inf')
        searcher.game_hist = frozenset(history)
        searcher.path = set(path)
        return searcher.negamax(self.state, 1, -bot.INF, bot.INF,
                               self.side, self.ki, self.na, self.nd, self.h, ply)

    def test_real_history_changes_value_with_warm_table(self):
        searcher = bot.Searcher()
        ordinary = self.score(searcher)
        self.assertNotEqual(ordinary, 0)
        # Synthetic histories exercise every child lookup, without relying on move order.
        expected = self.score(bot.Searcher(), history=self.children)
        self.assertEqual(expected, 0)
        self.assertEqual(self.score(searcher, history=self.children), expected)
        # A draw found under one history must not contaminate a later search either.
        self.assertEqual(self.score(searcher), ordinary)

    def test_search_path_changes_value_with_warm_table(self):
        searcher = bot.Searcher()
        self.assertNotEqual(self.score(searcher), 0)
        expected = self.score(bot.Searcher(), path=self.children)
        self.assertEqual(expected, 0)
        self.assertEqual(self.score(searcher, path=self.children), expected)

    def test_cached_move_remains_a_legal_hint(self):
        searcher = bot.Searcher()
        self.score(searcher)
        self.assertIn(searcher.tt[self.h], bot.gen_moves(self.state, self.side))


if __name__ == '__main__':
    unittest.main()
