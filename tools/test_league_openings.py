"""Regression tests for seeded prefixes, paired games, history and JSON replay."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import league
import Team28 as bot
from Tablut import Tablut


class FirstMovePlayer:
    def play_attacker(self, board):
        return bot.state_to_move(bot.gen_moves(bot.board_to_state(board), 'A')[0])

    def play_defender(self, board):
        return bot.state_to_move(bot.gen_moves(bot.board_to_state(board), 'D')[0])


class LeagueOpeningTests(unittest.TestCase):
    def setUp(self):
        self.module = SimpleNamespace(Player=FirstMovePlayer)

    def replay_opening(self, opening):
        game = Tablut()
        game.past_positions = [game.compute_zobrist_hash(True)]
        for ply, move in enumerate(opening):
            self.assertTrue(game.make_move(ply % 2 == 0, move))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(game.check_if_game_over(ply % 2 != 0))
        return bot.board_to_state(game.board)

    def test_same_seed_reproduces_and_different_seeds_vary(self):
        opening = league.generate_opening(7)
        Tablut()  # Resets global randomness, which must not affect the prefix RNG.
        self.assertEqual(opening, league.generate_opening(7))
        self.assertNotEqual(self.replay_opening(opening),
                            self.replay_opening(league.generate_opening(42)))

    def test_lengths_and_distinct_boards(self):
        for plies in (0, 4, 8):
            used = set()
            for seed in range(3):
                opening = league.generate_opening(seed, plies, used)
                self.assertEqual(len(opening), plies)
                self.replay_opening(opening)
            self.assertEqual(len(used), 1 if plies == 0 else 3)
        for plies in (-2, 3):
            with self.assertRaises(ValueError):
                league.generate_opening(0, plies)

    def test_terminal_prefix_is_rejected(self):
        cycle = [(3, 2), (22, 21), (2, 3), (21, 22)]
        rng = SimpleNamespace(choice=unittest.mock.Mock(side_effect=cycle * 100))
        with patch.object(league.random, 'Random', return_value=rng):
            with self.assertRaises(RuntimeError):
                league.generate_opening(0, 4)

    def test_pair_uses_same_opening_and_records_bot_moves(self):
        opening = league.generate_opening(7)
        original = json.loads(json.dumps(opening))
        for a_attacks in (True, False):
            record = league.play_game(self.module, self.module, a_attacks, 7, opening)
            self.assertEqual(record['opening'], original)
            self.assertEqual([turn['move'] for turn in record['moves'][:4]], original)
            self.assertTrue(all(turn['source'] == 'opening' for turn in record['moves'][:4]))
            self.assertEqual(record['moves'][4]['source'], 'bot')
            self.assertEqual(record['moves'][4]['side'], 'A')
            self.assertEqual(record['plies'], len(record['moves']))
            self.assertEqual(record['faults'], [])
            game = Tablut()
            for turn in record['moves']:
                self.assertTrue(game.make_move(turn['side'] == 'A', turn['move']))
        self.assertEqual(opening, original)

    def test_opening_history_is_kept_by_referee(self):
        # Scripted A and D moves are undone by the bots. Returning to the initial
        # board must draw immediately, even though it predates the bots' first calls.
        class UndoPlayer:
            def play_attacker(self, board):
                return [[0, 2], [0, 3]]

            def play_defender(self, board):
                return [[2, 3], [2, 4]]

        module = SimpleNamespace(Player=UndoPlayer)
        opening = [[[0, 3], [0, 2]], [[2, 4], [2, 3]]]
        record = league.play_game(module, module, True, 0, opening)
        self.assertEqual(record['result'], 'draw')
        self.assertEqual(record['plies'], 4)
        self.assertEqual(len(record['moves']), 4)

    def test_json_has_one_record_per_game_and_matching_pairs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'league.json')
            args = ['league.py', 'Team28', 'Team28', '--games', '4', '--seed', '7',
                    '--opening-plies', '4', '--json', path]
            with patch.object(sys, 'argv', args), patch.object(league, 'load', return_value=self.module):
                with contextlib.redirect_stdout(io.StringIO()):
                    league.main()
            with open(path, encoding='utf-8') as stream:
                records = json.load(stream)['games']
        self.assertEqual(len(records), 4)
        for first, second in (records[:2], records[2:]):
            self.assertEqual(first['opening'], second['opening'])
            self.assertEqual(first['seed'], second['seed'])
            self.assertNotEqual(first['a_role'], second['a_role'])
        self.assertNotEqual(records[0]['opening'], records[2]['opening'])


if __name__ == '__main__':
    unittest.main()
