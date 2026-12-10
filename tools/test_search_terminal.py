"""Regression tests for no-legal-move draws at the search horizon.

Run: python tools/test_search_terminal.py
"""
import contextlib
import io
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Team28 as bot
from Tablut import Tablut


def position(attackers, defenders, king):
    state = ['.'] * 81
    state[40] = 'X'
    for square in attackers:
        state[square] = 'A'
    for square in defenders:
        state[square] = 'D'
    if king is not None:
        state[king] = 'K'
    return tuple(state)


class SearchTerminalTests(unittest.TestCase):
    def score(self, state, side, depth=0):
        searcher = bot.Searcher()
        searcher.deadline = float('inf')
        king = state.index('K') if 'K' in state else -1
        return searcher.negamax(
            state, depth, -bot.INF, bot.INF, side, king,
            state.count('A'), state.count('D'), bot.zobrist_of(state, side), 0)

    def test_blocked_side_draws_at_horizon_and_above(self):
        positions = [
            (position([0, 8], [1, 9, 7, 17], 40), 'A'),
            (position([22, 30, 32, 38, 48, 42, 50, 58],
                      [31, 39, 41, 49], 40), 'D'),
        ]
        for state, side in positions:
            with self.subTest(side=side):
                self.assertEqual(bot.gen_moves(state, side), [])
                self.assertNotEqual(bot.evaluate_plain(state, side), 0)
                referee = Tablut()
                referee.board = [list(state[r:r + 9]) for r in range(0, 81, 9)]
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertTrue(referee.check_if_game_over(side == 'A'))
                self.assertIsNone(referee.winner)
                for depth in (0, 1):
                    self.assertEqual(self.score(state, side, depth), 0)

    def test_wins_take_priority_over_no_moves(self):
        escaped = position([2, 10, 18], [1, 9], 0)
        captured = position([0, 8], [1, 9, 7, 17], None)
        self.assertEqual(bot.gen_moves(escaped, 'D'), [])
        self.assertEqual(bot.gen_moves(captured, 'A'), [])
        self.assertEqual(self.score(escaped, 'D'), bot.WIN)
        self.assertEqual(self.score(captured, 'A'), bot.WIN)

    def test_mobile_horizon_uses_static_evaluation(self):
        state = bot.board_to_state(Tablut().board)
        for side in ('A', 'D'):
            self.assertTrue(bot.gen_moves(state, side))
            self.assertEqual(self.score(state, side), bot.evaluate_plain(state, side))

    def test_move_existence_matches_generator(self):
        # A private RNG remains independent of the referee's global random.seed().
        rng = random.Random(17)
        state = bot.board_to_state(Tablut().board)
        for _ in range(80):
            for side in ('A', 'D'):
                self.assertEqual(bot.has_legal_move(state, side),
                                 bool(bot.gen_moves(state, side)))
            side = 'A' if _ % 2 == 0 else 'D'
            moves = bot.gen_moves(state, side)
            if not moves:
                break
            state, _alive = bot.apply_move(state, rng.choice(moves), side)

    def test_empty_throne_can_be_crossed_but_not_used_as_destination(self):
        # The only possible attacker move is from 39 through throne 40 to square 41.
        state = position([0, 39], [1, 9, 30, 38, 48], 10)
        self.assertTrue(bot.has_legal_move(state, 'A'))
        blocked = list(state)
        blocked[41] = 'D'
        self.assertEqual(bot.gen_moves(tuple(blocked), 'A'), [])
        self.assertFalse(bot.has_legal_move(tuple(blocked), 'A'))


if __name__ == '__main__':
    unittest.main()
