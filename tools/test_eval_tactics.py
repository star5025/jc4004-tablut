"""Check tactical features against legal moves and the official capture rules."""
import os
import random
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Team28 as bot
from Tablut import Tablut


def position(attackers, king, defenders=()):
    state = ['.'] * 81
    state[40] = 'X'
    for square in attackers:
        state[square] = 'A'
    for square in defenders:
        state[square] = 'D'
    state[king] = 'K'
    return tuple(state)


def referee_capture_exists(state):
    game = Tablut()
    for move in bot.gen_moves(state, 'A'):
        game.board = [list(state[row:row + 9]) for row in range(0, 81, 9)]
        if not game.make_move(True, bot.state_to_move(move)):
            raise AssertionError('Generated an illegal move')
        if 'K' not in bot.board_to_state(game.board):
            return True
    return False


class TacticalEvaluationTests(unittest.TestCase):
    def test_capture_detection_in_each_king_zone(self):
        cases = [
            ('ordinary sandwich', position([19, 12], 20), True),
            ('four attackers at throne', position([31, 39, 49, 43], 40), True),
            ('three attackers beside throne', position([22, 30, 35], 31), True),
            ('move through empty throne', position([37, 43], 38), True),
            ('no attacker can fill gap', position([31, 39, 49], 40), False),
            ('defender blocks incoming attacker', position([31, 39, 49, 43], 40, [42]), False),
            ('too few attackers at throne', position([31, 39, 43], 40), False),
        ]
        for label, state, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(referee_capture_exists(state), expected)
                self.assertEqual(bot.can_capture_king(state, state.index('K')), expected)

    def test_original_features_keep_their_order(self):
        state = bot.INITIAL_STATE
        self.assertEqual(bot.features(state, 40, 16, 8), (4, 0, 0, 0, 4, 0, 0))

    def test_escape_lanes_match_legal_king_edge_moves(self):
        for state in (position([0, 80], 13),
                      position([0, 80], 13, [4, 12, 14, 22]),
                      position([0, 80], 38)):
            king = state.index('K')
            escapes = [move for move in bot.gen_moves(state, 'D')
                       if move[0] == king and
                       (move[1] // 9 in (0, 8) or move[1] % 9 in (0, 8))]
            features = bot.features(state, king, state.count('A'), state.count('D'))
            self.assertEqual(features[5], len(escapes))
            with patch.object(bot, 'W_WIN_NEXT_MOVE', 0):
                baseline = bot.evaluate_plain(state, 'D')
            bonus = bot.W_WIN_NEXT_MOVE if escapes else 0
            self.assertEqual(bot.evaluate_plain(state, 'D') - baseline, bonus)

    def test_capture_tempo_bonus_applies_to_attacker_turn(self):
        state = position([19, 12], 20, [11, 29, 22])
        for side in ('A', 'D'):
            with patch.object(bot, 'W_WIN_NEXT_MOVE', 0):
                baseline = bot.evaluate_plain(state, side)
            bonus = bot.W_WIN_NEXT_MOVE if side == 'A' else 0
            self.assertEqual(bot.evaluate_plain(state, side) - baseline,
                             bonus)
            self.assertLess(abs(bot.evaluate_plain(state, side)), bot.WIN - 1000)

    def test_each_side_can_have_its_own_immediate_winning_opportunity(self):
        state = position([19, 12], 20)
        for side in ('A', 'D'):
            with patch.object(bot, 'W_WIN_NEXT_MOVE', 0):
                baseline = bot.evaluate_plain(state, side)
            self.assertEqual(bot.evaluate_plain(state, side) - baseline,
                             bot.W_WIN_NEXT_MOVE)

    def test_capture_detection_matches_full_enumeration_on_played_positions(self):
        rng = random.Random(31)
        checked = 0
        for _ in range(4):
            state, side = bot.INITIAL_STATE, 'A'
            for _ in range(35):
                king = state.index('K')
                if bot.game_result(state, side) is not None:
                    break
                self.assertEqual(bot.can_capture_king(state, king), referee_capture_exists(state))
                checked += 1
                moves = bot.gen_moves(state, side)
                if not moves:
                    break
                state, alive = bot.apply_move(state, rng.choice(moves), side)
                if not alive:
                    break
                side = bot._other(side)
        self.assertGreater(checked, 50)


if __name__ == '__main__':
    unittest.main()
