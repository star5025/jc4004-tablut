"""Fault attribution, fallback telemetry, experiment metadata and checkpoints."""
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
from test_league_openings import FirstMovePlayer


class IllegalPlayer(FirstMovePlayer):
    def play_attacker(self, board):
        return [[0, 0], [0, 1]]

    play_defender = play_attacker


class CrashingPlayer(FirstMovePlayer):
    def play_attacker(self, board):
        raise RuntimeError('injected player failure')

    play_defender = play_attacker


class MalformedPlayer(FirstMovePlayer):
    def play_attacker(self, board):
        return None

    play_defender = play_attacker


class LeagueMetricsTests(unittest.TestCase):
    def setUp(self):
        self.clean = SimpleNamespace(Player=FirstMovePlayer)

    def test_fault_is_counted_once_for_responsible_player(self):
        for player, kind in ((IllegalPlayer, 'illegal_move'), (CrashingPlayer, 'exception')):
            for a_attacks in (True, False):
                with self.subTest(player=player, a_attacks=a_attacks):
                    record = league.play_game(SimpleNamespace(Player=player), self.clean,
                                              a_attacks, 0, opening=[])
                    self.assertEqual(record['result'], 'b')
                    self.assertEqual(len(record['faults']), 1)
                    self.assertEqual(record['faults'][0]['player'], 'a')
                    self.assertEqual(record['faults'][0]['kind'], kind)
                    self.assertEqual(league.summarise('A', 'a', [record])['faults'], 1)
                    self.assertEqual(league.summarise('B', 'b', [record])['faults'], 0)

    def test_referee_timeout_is_attributed_after_role_swap(self):
        for a_attacks in (True, False):
            with patch.object(league.framework, 'TIME_BUDGET', 60.0):
                with patch.object(league.time, 'time', side_effect=[100.0, 161.0]):
                    record = league.play_game(self.clean, self.clean, a_attacks, 0, opening=[])
            guilty = 'a' if a_attacks else 'b'
            innocent = 'b' if a_attacks else 'a'
            self.assertEqual(league.summarise(guilty, guilty, [record])['timeouts'], 1)
            self.assertEqual(league.summarise(innocent, innocent, [record])['timeouts'], 0)

    def test_search_fallbacks_are_visible_without_referee_forfeit(self):
        with patch.object(bot.Searcher, 'search', side_effect=RuntimeError('injected search failure')):
            record = league.play_game(bot, self.clean, True, 0, opening=[])
        stats = record['players']['a']
        self.assertEqual(record['faults'], [])
        self.assertGreater(stats['search_fallbacks'], 0)
        self.assertEqual(stats['search_fallbacks'], record['stderr'].count('[Tablut] search failed'))
        self.assertTrue(stats['fallback_tracking_complete'])
        self.assertFalse(record['players']['b']['fallback_tracking_complete'])
        self.assertGreaterEqual(stats['seconds'], stats['bot_seconds'])
        summary = league.summarise('A', 'a', [record])
        self.assertEqual(summary['search_fallbacks'], stats['search_fallbacks'])

    def test_per_player_time_and_move_counts_are_consistent(self):
        with patch.object(league.time, 'perf_counter', side_effect=lambda: next(ticks)):
            ticks = iter(i / 10 for i in range(10000))
            record = league.play_game(self.clean, self.clean, True, 0)
        for label in ('a', 'b'):
            stats = record['players'][label]
            self.assertEqual(stats['opening_moves'], 2)
            self.assertGreater(stats['bot_moves'], 0)
            self.assertAlmostEqual(stats['seconds'],
                                   0.1 * (stats['bot_moves'] + stats['opening_moves']))
            self.assertAlmostEqual(stats['seconds'], stats['bot_seconds'] + stats['opening_seconds'])
            self.assertAlmostEqual(league.summarise(label, label, [record])['mean_own_seconds'],
                                   stats['seconds'])

    def test_malformed_return_produces_error_record_not_fake_win(self):
        record = league.play_game(SimpleNamespace(Player=MalformedPlayer), self.clean,
                                  True, 0, opening=[])
        self.assertEqual(record['result'], 'error')
        self.assertIn('referee_error', record)
        summary = league.summarise('A', 'a', [record])
        self.assertEqual(summary['errors'], 1)
        self.assertEqual(summary['losses'], 0)

    def test_metadata_records_loaded_file_and_weights(self):
        data = league.player_metadata(bot.__file__, bot)
        self.assertEqual(data['sha256'], league.file_hash(bot.__file__))
        self.assertEqual(data['weights']['W_CAPTURE_THREAT'], bot.W_CAPTURE_THREAT)
        self.assertEqual(data['settings']['TIME_LIMIT'], bot.TIME_LIMIT)

    def test_nonfinite_invalid_move_can_still_be_exported(self):
        class NonfinitePlayer:
            def play_attacker(self, board):
                return [[float('nan'), 0], [0, 1]]

        record = league.play_game(SimpleNamespace(Player=NonfinitePlayer), self.clean,
                                  True, 0, opening=[])
        self.assertIn('move_repr', record['moves'][0])
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'result.json')
            league.write_results(path, {}, [record], 'A', 'B')
            with open(path, encoding='utf-8') as stream:
                self.assertEqual(json.load(stream)['completed_games'], 1)

    def test_completed_game_is_saved_before_interruption(self):
        original = league.play_game
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'result.json')
            args = ['league.py', 'Team28', 'Team28', '--games', '4', '--json', path]
            first = original(self.clean, self.clean, True, 0)
            with patch.object(sys, 'argv', args), patch.object(league, 'load', return_value=self.clean):
                with patch.object(league, 'play_game', side_effect=[first, KeyboardInterrupt]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaises(KeyboardInterrupt):
                            league.main()
            with open(path, encoding='utf-8') as stream:
                data = json.load(stream)
        self.assertEqual(data['schema_version'], 2)
        self.assertEqual(len(data['games']), 1)
        self.assertEqual(data['experiment']['scheduled_games'], 4)
        self.assertEqual(data['experiment']['referee_budget'], 60.0)

    def test_atomic_write_failure_keeps_previous_report(self):
        record = league.play_game(self.clean, self.clean, True, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'result.json')
            with open(path, 'w', encoding='utf-8') as stream:
                stream.write('previous report')
            with patch.object(league.os, 'replace', side_effect=OSError('injected write failure')):
                with self.assertRaises(OSError):
                    league.write_results(path, {}, [record], 'A', 'B')
            with open(path, encoding='utf-8') as stream:
                self.assertEqual(stream.read(), 'previous report')
            self.assertEqual(os.listdir(directory), ['result.json'])


if __name__ == '__main__':
    unittest.main()
