"""Check state resets when the official framework reuses a Player across games."""
import os
import sys
import unittest
import contextlib
import io
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Team28 as bot
from Tablut import Tablut


def choose_first(searcher, state, side, *args):
    return bot.gen_moves(state, side)[0], 1


def board(state):
    return [list(state[row:row + 9]) for row in range(0, 81, 9)]


class PlayerLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.opening = bot.board_to_state(Tablut().board)
        self.search_patch = patch.object(bot.Searcher, 'search', choose_first)
        self.search_patch.start()
        self.addCleanup(self.search_patch.stop)

    def mark_previous_game(self, player):
        player.remaining = 12.0
        player.hist.add(-1)
        player.searcher.tt[-1] = (0, 1)
        return player.searcher

    def assert_reset(self, player, old_searcher):
        self.assertGreater(player.remaining, 50.0)
        self.assertEqual(player.plies, 1)
        self.assertNotIn(-1, player.hist)
        self.assertNotIn(-1, player.searcher.tt)
        self.assertIsNot(player.searcher, old_searcher)

    def test_attacker_reused_with_nearby_opening(self):
        player = bot.Player()
        player.play_attacker(board(self.opening))
        self.assertEqual(sum(a != b for a, b in zip(player.last_state, self.opening)), 2)
        previous = self.mark_previous_game(player)
        player.play_attacker(board(self.opening))
        self.assert_reset(player, previous)

    def test_defender_reused_for_every_legal_attacker_opening(self):
        first_move = bot.gen_moves(self.opening, 'A')[0]
        previous_opening, _ = bot.apply_move(self.opening, first_move, 'A')
        for move in bot.gen_moves(self.opening, 'A'):
            with self.subTest(attacker_move=move):
                first_board, _ = bot.apply_move(self.opening, move, 'A')
                player = bot.Player()
                player.play_defender(board(previous_opening))
                previous = self.mark_previous_game(player)
                # The new opponent may choose a different first move in the next game.
                player.play_defender(board(first_board))
                self.assert_reset(player, previous)

    def test_repeated_defender_opening_resets(self):
        move = bot.gen_moves(self.opening, 'A')[0]
        state, _ = bot.apply_move(self.opening, move, 'A')
        player = bot.Player()
        player.play_defender(board(state))
        previous = self.mark_previous_game(player)
        player.play_defender(board(state))
        self.assert_reset(player, previous)

    def test_opening_matches_official_referee(self):
        self.assertEqual(bot.INITIAL_STATE, self.opening)
        self.assertEqual(bot.DEFENDER_OPENINGS, frozenset(
            bot.apply_move(self.opening, move, 'A')[0]
            for move in bot.gen_moves(self.opening, 'A')))

    def test_complete_games_reuse_players(self):
        attacker, defender = bot.Player(), bot.Player()
        for _ in range(2):
            game = Tablut()
            with contextlib.redirect_stdout(io.StringIO()):
                game.play(attacker, defender)
            self.assertEqual(attacker.plies + defender.plies, game.rounds_played)
            self.assertNotIn(-1, attacker.hist)
            self.assertNotIn(-1, defender.hist)
            self.mark_previous_game(attacker)
            self.mark_previous_game(defender)

    def test_continuing_game_keeps_time_and_history(self):
        for side in ('A', 'D'):
            with self.subTest(side=side):
                state = self.opening
                if side == 'D':
                    state, _ = bot.apply_move(state, bot.gen_moves(state, 'A')[0], 'A')
                player = bot.Player()
                player._play(board(state), side)
                previous = self.mark_previous_game(player)
                enemy = bot._other(side)
                incoming, _ = bot.apply_move(
                    player.last_state, bot.gen_moves(player.last_state, enemy)[0], enemy)
                player._play(board(incoming), side)
                self.assertIs(player.searcher, previous)
                self.assertEqual(player.plies, 2)
                self.assertIn(-1, player.hist)
                self.assertLessEqual(player.remaining, 12.0)

    def test_different_defender_opening_reached_in_same_game_keeps_state(self):
        # A moves one piece, D moves and returns a piece, A moves another piece
        # and returns the first. The resulting board is a DIFFERENT possible
        # defender opening, but has never occurred in this ongoing game.
        referee = Tablut()
        referee.past_positions = [referee.compute_zobrist_hash(True)]
        player = bot.Player()
        sequence = [(3, 2), (22, 21), (5, 6), (21, 22), (2, 3)]
        for ply, move in enumerate(sequence):
            if ply % 2:
                with patch.object(bot.Searcher, 'search', return_value=(move, 1)):
                    returned = player.play_defender(referee.board)
                self.assertEqual(returned, bot.state_to_move(move))
            self.assertTrue(referee.make_move(ply % 2 == 0, bot.state_to_move(move)))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(referee.check_if_game_over(ply % 2 != 0))
        state = bot.board_to_state(referee.board)
        self.assertIn(state, bot.DEFENDER_OPENINGS)
        self.assertNotIn(bot.zobrist_of(state, 'D'), player.hist)
        previous = self.mark_previous_game(player)
        history = player.hist.copy()
        with patch.object(bot.Searcher, 'search', return_value=((22, 21), 1)):
            move = player.play_defender(referee.board)
        self.assertTrue(referee.make_move(False, move))
        self.assertIs(player.searcher, previous)
        self.assertEqual(player.plies, 3)
        self.assertLessEqual(player.remaining, 12.0)
        self.assertTrue(history.issubset(player.hist))

    def test_defender_search_sees_initial_attacker_history(self):
        player = bot.Player()
        state, _ = bot.apply_move(self.opening, bot.gen_moves(self.opening, 'A')[0], 'A')
        initial_hash = bot.zobrist_of(self.opening, 'A')
        observed = []

        def inspect_history(searcher, state, side, ki, na, nd, h, budget, history):
            observed.append((h, history.copy()))
            return bot.gen_moves(state, side)[0], 1

        with patch.object(bot.Searcher, 'search', inspect_history):
            player.play_defender(board(state))
        self.assertEqual(len(observed), 1)
        self.assertIn(initial_hash, observed[0][1])
        self.assertIn(observed[0][0], observed[0][1])
        self.assertIn(initial_hash, player.hist)
        self.assertEqual(player.search_errors, 0)

    def test_role_change_resets_even_for_nonopening_board(self):
        player = bot.Player()
        player.play_attacker(board(self.opening))
        state = player.last_state
        player.play_defender(board(state))
        previous = self.mark_previous_game(player)
        # A role change can differ by only one normal move, just like continuing play.
        player.play_attacker(board(player.last_state))
        self.assert_reset(player, previous)


if __name__ == '__main__':
    unittest.main()
