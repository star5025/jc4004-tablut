"""Regression checks for completeness-test sampling and comparison."""
import contextlib
import io
import unittest
from unittest.mock import patch

import check_complete as complete
from Tablut import Tablut


class CompletenessSamplingTests(unittest.TestCase):
    def test_distinct_boards_and_both_sides(self):
        samples = complete.sample_positions(5)
        self.assertEqual(len({state for state, side, plies in samples}), 5)
        self.assertEqual([side for state, side, plies in samples], ['A', 'D', 'A', 'D', 'A'])
        for state, side, plies in samples:
            self.assertLessEqual(plies, 25)
            referee = Tablut()
            referee.board = [list(state[row:row + 9]) for row in range(0, 81, 9)]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(referee.check_if_game_over(side == 'A'))

    def test_seed_reproduces_boards_despite_referee_random_reset(self):
        first = complete.sample_positions(5, seed=7)
        Tablut()
        self.assertEqual(complete.sample_positions(5, seed=7), first)
        other = complete.sample_positions(5, seed=42)
        self.assertNotEqual([state for state, side, plies in first],
                            [state for state, side, plies in other])

    def test_comparison_detects_a_missing_move(self):
        state, side, plies = complete.sample_positions(1)[0]
        moves = complete.bot.gen_moves(state, side)
        with patch.object(complete, 'sample_positions', return_value=[(state, side, plies)]):
            with patch.object(complete.bot, 'gen_moves', return_value=moves[1:]):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(complete.run(1), 1)
        self.assertIn('0 extra, 1 missing', output.getvalue())


if __name__ == '__main__':
    unittest.main()
