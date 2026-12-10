# ============================================================ 50_policy

# League scoring is 2 for a win, 1 for a draw, 0 for a loss, so a repetition is not a
# failure but a usable resource: the rules declare a draw as soon as any earlier position
# (side to move included) appears again.
#
# Scoring a repetition as 0 inside the search lets the engine weigh it by itself:
#   when ahead it avoids repetition, so a win is not thrown away;
#   when behind it seeks repetition, turning a 0 into a 1.
#
# 40_search inlines this test (`ch in ghist or ch in path`) because it runs dozens of
# times per node and a call would cost more than the comparison. This is the same
# definition, exposed for the Player and the tool scripts.

DRAW_VALUE = 0


def is_repetition(h, game_hist, path):
    """True if this position has already occurred: real game history, or an ancestor on the current path."""
    return h in game_hist or h in path
