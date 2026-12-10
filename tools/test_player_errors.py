"""Fault-injection tests for diagnostics, legal fallback and search cleanup."""
import contextlib
import io
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Team28 as bot
from Tablut import Tablut


class PlayerErrorTests(unittest.TestCase):
    def test_search_failure_reports_and_returns_legal_move_for_both_sides(self):
        for side in ('A', 'D'):
            with self.subTest(side=side):
                referee = Tablut()
                if side == 'D':
                    state = bot.board_to_state(referee.board)
                    move = bot.gen_moves(state, 'A')[0]
                    self.assertTrue(referee.make_move(True, bot.state_to_move(move)))
                player = bot.Player()
                original_board = [row[:] for row in referee.board]
                stderr, stdout = io.StringIO(), io.StringIO()
                with patch.object(bot.Searcher, 'search', side_effect=RuntimeError('injected fault')):
                    with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):
                        move = player._play(referee.board, side)
                self.assertEqual(player.search_errors, 1)
                self.assertEqual(player.last_search_error, 'RuntimeError: injected fault')
                self.assertIn('Traceback', stderr.getvalue())
                self.assertIn('injected fault', stderr.getvalue())
                self.assertEqual(stdout.getvalue(), '')
                self.assertEqual(referee.board, original_board)
                self.assertTrue(referee.make_move(side == 'A', move))
                self.assertEqual(player.last_state, bot.board_to_state(referee.board))
                self.assertIn(bot.zobrist_of(player.last_state, bot._other(side)), player.hist)
                self.assertLessEqual(player.remaining, bot.TIME_LIMIT)

    def test_invalid_search_results_use_legal_fallback(self):
        for result in (None, (None, 0), ((0, 80), 1), ([(0, 0), (0, 1)], 1)):
            with self.subTest(result=result):
                referee = Tablut()
                player = bot.Player()
                stderr = io.StringIO()
                with patch.object(bot.Searcher, 'search', return_value=result):
                    with contextlib.redirect_stderr(stderr):
                        move = player.play_attacker(referee.board)
                self.assertEqual(player.search_errors, 1)
                self.assertIn('search failed', stderr.getvalue())
                self.assertTrue(referee.make_move(True, move))

    def test_next_turn_uses_clean_searcher_and_keeps_game_state(self):
        referee = Tablut()
        player = bot.Player()
        failed_searcher = []

        def fail(searcher, *args):
            searcher.tt[-1] = (0, 1)
            failed_searcher.append(searcher)
            raise RuntimeError('broken search cache')

        with patch.object(bot.Searcher, 'search', fail):
            with contextlib.redirect_stderr(io.StringIO()):
                move = player.play_attacker(referee.board)
        self.assertIsNot(player.searcher, failed_searcher[0])
        self.assertNotIn(-1, player.searcher.tt)
        self.assertTrue(referee.make_move(True, move))
        state = bot.board_to_state(referee.board)
        opponent = bot.gen_moves(state, 'D')[0]
        self.assertTrue(referee.make_move(False, bot.state_to_move(opponent)))
        player.remaining = 12.0
        old_history = player.hist.copy()
        state = bot.board_to_state(referee.board)
        best = bot.gen_moves(state, 'A')[0]
        with patch.object(player.searcher, 'search', return_value=(best, 1)):
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                player.play_attacker(referee.board)
        self.assertEqual(stderr.getvalue(), '')
        self.assertEqual(player.search_errors, 1)
        self.assertEqual(player.plies, 2)
        self.assertLessEqual(player.remaining, 12.0)
        self.assertTrue(old_history.issubset(player.hist))

    def test_invalid_board_reports_and_raises(self):
        for board in (None, [], [['.'] * 8 for _ in range(9)], [['?'] * 9 for _ in range(9)]):
            with self.subTest(board=board):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    with self.assertRaises((TypeError, ValueError)):
                        bot.Player().play_attacker(board)
                self.assertIn('invalid board', stderr.getvalue())
                self.assertIn('Traceback', stderr.getvalue())


class SearchCleanupTests(unittest.TestCase):
    def setUp(self):
        self.state = bot.INITIAL_STATE
        self.h = bot.zobrist_of(self.state, 'A')

    def search(self, searcher):
        return searcher.search(self.state, 'A', 40, 16, 8, self.h, 1.0, {self.h})

    def test_budget_interrupt_is_normal_and_cleans_root_path(self):
        searcher = bot.Searcher()
        with patch.object(searcher, 'negamax', side_effect=bot.SearchTimeout):
            move, depth = self.search(searcher)
        self.assertIn(move, bot.gen_moves(self.state, 'A'))
        self.assertEqual(depth, 0)
        self.assertEqual(searcher.path, set())

    def test_unexpected_timeout_is_reported_as_a_fault(self):
        player = bot.Player()
        stderr = io.StringIO()
        with patch.object(bot, 'evaluate', side_effect=TimeoutError('unexpected operation timeout')):
            with contextlib.redirect_stderr(stderr):
                move = player.play_attacker(Tablut().board)
        self.assertEqual(player.search_errors, 1)
        self.assertIn('unexpected operation timeout', stderr.getvalue())
        self.assertTrue(Tablut().make_move(True, move))

    def test_recursive_error_unwinds_every_added_path_entry(self):
        searcher = bot.Searcher()
        searcher.deadline = float('inf')
        searcher.path = {self.h}
        with patch.object(bot, 'evaluate', side_effect=RuntimeError('leaf failure')):
            with self.assertRaisesRegex(RuntimeError, 'leaf failure'):
                searcher.negamax(self.state, 2, -bot.INF, bot.INF,
                                 'A', 40, 16, 8, self.h, 0)
        self.assertEqual(searcher.path, {self.h})


if __name__ == '__main__':
    unittest.main()
