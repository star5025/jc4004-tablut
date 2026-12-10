"""Regression tests for per-game time allocation and low-time fallback."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Team28 as bot
from Tablut import Tablut


class PlayerTimeTests(unittest.TestCase):
    def test_low_remaining_time_disables_search_budget(self):
        player = bot.Player()
        for remaining in (bot.SAFETY + 0.25, bot.SAFETY, 1.0, 0.03, 0.0):
            with self.subTest(remaining=remaining):
                player.remaining = remaining
                self.assertEqual(player._budget(), 0.0)

    def test_budget_shrinks_without_a_fixed_minimum(self):
        player = bot.Player()
        player.plies = 1
        budgets = []
        for remaining in (60.0, 20.0, bot.SAFETY + 0.3):
            player.remaining = remaining
            budget = player._budget()
            self.assertGreater(budget, 0)
            self.assertLessEqual(budget, 1.6)
            self.assertLessEqual(budget, remaining - bot.SAFETY)
            budgets.append(budget)
        self.assertGreater(budgets[0], budgets[1])
        self.assertGreater(budgets[1], budgets[2])
        self.assertLess(budgets[2], 0.06)

    def test_already_spent_time_is_deducted_before_search(self):
        player = bot.Player()
        player.remaining = bot.SAFETY + 0.4
        self.assertEqual(player._budget(elapsed=0.2), 0.0)

    def continuing_position(self):
        state = bot.board_to_state(Tablut().board)
        after_us, _ = bot.apply_move(state, bot.gen_moves(state, 'A')[0], 'A')
        incoming, _ = bot.apply_move(after_us, bot.gen_moves(after_us, 'D')[0], 'D')
        player = bot.Player()
        player.last_state = after_us
        player.last_side = 'A'
        return player, incoming

    def test_low_time_returns_legal_move_without_search(self):
        for remaining in (bot.SAFETY, 0.03, 0.0):
            with self.subTest(remaining=remaining):
                player, state = self.continuing_position()
                player.remaining = remaining
                board = [list(state[row:row + 9]) for row in range(0, 81, 9)]
                with patch.object(player.searcher, 'search') as search:
                    move = player.play_attacker(board)
                search.assert_not_called()
                encoded = (move[0][0] * 9 + move[0][1], move[1][0] * 9 + move[1][1])
                self.assertIn(encoded, bot.gen_moves(state, 'A'))
                self.assertGreaterEqual(player.remaining, 0.0)
                self.assertLessEqual(player.remaining, remaining)

    def test_normal_time_calls_search_and_accounts_for_whole_call(self):
        player, state = self.continuing_position()
        player.remaining = 20.0
        move = bot.gen_moves(state, 'A')[0]
        board = [list(state[row:row + 9]) for row in range(0, 81, 9)]
        with patch.object(player.searcher, 'search', return_value=(move, 1)) as search:
            with patch.object(bot.time, 'perf_counter', side_effect=[100.0, 100.2, 100.5]):
                player.play_attacker(board)
        search.assert_called_once()
        budget = search.call_args.args[6]
        self.assertAlmostEqual(budget, (20.0 - 0.2 - bot.SAFETY) / 54)
        self.assertAlmostEqual(player.remaining, 19.5)


if __name__ == '__main__':
    unittest.main()
