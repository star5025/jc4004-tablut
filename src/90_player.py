# ============================================================ 90_player


class Player:
    """The interface class the framework expects; it only ever calls play_attacker
    and play_defender.

    Exactly three things live here, and nothing else:
      1. convert the framework's 9x9 list to a flat tuple, and a move back to the framework form
      2. keep the 60-second per-game budget under control
      3. return a legal move no matter what (exception, timeout, failed search)
    Rules, search and evaluation decisions all sit below this layer.
    """

    def __init__(self):
        self.searcher = Searcher()
        self.remaining = TIME_LIMIT
        self.hist = set()
        self.plies = 0
        self.last_state = None

    # ------------------------------------------------------------ game state
    def _start_game(self):
        self.remaining = TIME_LIMIT
        self.hist = set()
        self.plies = 0
        self.searcher = Searcher()

    def _is_new_game(self, state):
        """The framework may reuse one Player object across games. A new game is
        inferred from how many squares differ from the board handed back last time.

        A normal move changes 2 to 6 squares (origin, destination, plus at most four
        captives). A difference outside that range means the game has changed.
        """
        last = self.last_state
        if last is None:
            return True
        diff = 0
        for a, b in zip(state, last):
            if a != b:
                diff += 1
        return not (2 <= diff <= 6)

    def _budget(self):
        """Split the remaining time across the moves still expected.

        Units matter here: self.plies counts our own moves, not rounds. A measured
        game is about 30 rounds, i.e. about 30 moves for us (60 moves for both sides),
        so the 55 below overestimates by roughly 1.8x and each move spends only about
        half of the time budget it could. The constant needs re-measuring on a stable
        machine; do not tune it on this one.
        """
        usable = self.remaining - SAFETY
        if usable <= 0.25:
            return 0.05
        moves_left = 55 - self.plies
        if moves_left < 4:
            moves_left = 4
        b = usable / moves_left
        if b > 1.6:
            b = 1.6
        if b < 0.06:
            b = 0.06
        return b

    # ------------------------------------------------------------ main path
    def _play(self, board, side):
        t0 = time.time()

        try:
            state = tuple(ch for row in board for ch in row)
        except Exception:
            return [[0, 0], [0, 1]]

        if self._is_new_game(state):
            self._start_game()
        self.plies += 1

        ki = state.index(KING) if KING in state else -1
        na = state.count(ATTACKER)
        nd = state.count(DEFENDER)
        h = zobrist_of(state, side)
        self.hist.add(h)

        mv = None
        try:
            mv, _depth = self.searcher.search(state, side, ki, na, nd, h,
                                               self._budget(), self.hist)
        except Exception:
            mv = None

        if mv is None:
            legal = gen_moves(state, side)
            mv = legal[0] if legal else None

        if mv is None:
            self.last_state = state
            self.remaining -= (time.time() - t0)
            return [[0, 0], [0, 0]]

        child, _, _, _, ch = apply_move_full(state, mv, side, ki, na, nd, h)
        self.hist.add(ch)
        self.last_state = child
        self.remaining -= (time.time() - t0)

        if self.remaining < 0:
            self.remaining = 0.0
        return state_to_move(mv)

    def play_attacker(self, board):
        return self._play(board, ATTACKER)

    def play_defender(self, board):
        return self._play(board, DEFENDER)
