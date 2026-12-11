"""Regression checks for matching self-play and referee time limits."""
import contextlib
import io
import sys
import unittest
from unittest.mock import patch

import selfplay


class SelfplayTimeTests(unittest.TestCase):
    def test_default_and_custom_limits_reach_both_players_and_referee(self):
        for arguments, expected in ((['selfplay.py'], 20.0),
                                    (['selfplay.py', '2', '3'], 3.0),
                                    (['selfplay.py', '1', '60'], 60.0)):
            with self.subTest(arguments=arguments):
                def inspect_game(game, attacker, defender):
                    self.assertEqual(selfplay.framework.TIME_BUDGET, expected)
                    self.assertEqual(attacker.remaining, expected)
                    self.assertEqual(defender.remaining, expected)

                with patch.object(sys, 'argv', arguments):
                    with patch.object(selfplay.bot, 'TIME_LIMIT', 999.0):
                        with patch.object(selfplay.framework, 'TIME_BUDGET', 999.0):
                            with patch.object(selfplay.Tablut, 'play', inspect_game):
                                with contextlib.redirect_stdout(io.StringIO()):
                                    selfplay.main()

    def test_referee_penalises_exceeding_requested_limit(self):
        # Simulate 21 seconds spent before pressing a 20-second chess clock.
        # The fake clock avoids sleeping or relying on scheduler timing.
        with patch.object(sys, 'argv', ['selfplay.py', '1', '20']):
            with patch.object(selfplay.bot, 'TIME_LIMIT', 60.0):
                with patch.object(selfplay.framework, 'TIME_BUDGET', 60.0):
                    with patch.object(selfplay.bot.Player, 'play_attacker',
                                      return_value=[[0, 3], [0, 2]]):
                        with patch.object(selfplay.time, 'time',
                                          side_effect=[100.0, 100.0, 121.0, 121.0]):
                            with contextlib.redirect_stdout(io.StringIO()) as output:
                                selfplay.main()
        self.assertIn('Attackers exceeded time limit!', output.getvalue())


if __name__ == '__main__':
    unittest.main()
