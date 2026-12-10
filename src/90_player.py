# ============================================================ 90_player


# 【对局边界】裁判从固定布局开始，攻方先走。守方第一次收到的是攻方走一招后的棋盘。
# 预计算所有守方开局，按完整棋盘精确匹配，避免用“相差几格”猜测新局。
INITIAL_STATE = tuple(
    '...AAA...'
    '....A....'
    '....D....'
    'A...D...A'
    'AADDKDDAA'
    'A...D...A'
    '....D....'
    '....A....'
    '...AAA...'
)
DEFENDER_OPENINGS = frozenset(
    apply_move(INITIAL_STATE, move, ATTACKER)[0]
    for move in gen_moves(INITIAL_STATE, ATTACKER)
)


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
        self.last_side = None

    # ------------------------------------------------------------ game state
    def _start_game(self):
        self.remaining = TIME_LIMIT
        self.hist = set()
        self.plies = 0
        self.searcher = Searcher()
        self.last_state = None
        self.last_side = None

    def _is_new_game(self, state, side):
        """Recognise official game starts, including the defender's first turn.

        Custom starting positions require a fresh Player: the board-only interface
        cannot identify every boundary between arbitrary positions.
        """
        if self.last_state is None or side != self.last_side:
            return True
        # 同局再次到达相同开局及走子方时，裁判已判重复和棋，不会再调用玩家。
        if side == ATTACKER:
            return state == INITIAL_STATE
        return state in DEFENDER_OPENINGS

    def _budget(self, elapsed=0.0):
        """Divide usable game time over expected remaining own moves.

        elapsed includes preparation already spent during the current call.
        A zero budget requests the legal-move fallback without starting a search.
        """
        usable = self.remaining - elapsed - SAFETY
        if usable <= 0.25:
            return 0.0
        # TODO：用正式60秒预算、多种对手、交换攻守的对局统计校准55。
        # 记录每方步数的均值及长局分位数；这里只数己方步数，不是双方合计步数或搜索深度。
        expected_own_moves = 55
        moves_left = max(4, expected_own_moves - self.plies)
        # 【时间安全】预算随可用时间缩小，不设置固定的最低搜索时长。
        return min(1.6, usable / moves_left)

    # ------------------------------------------------------------ main path
    def _play(self, board, side):
        t0 = time.perf_counter()

        try:
            state = tuple(ch for row in board for ch in row)
        except Exception:
            return [[0, 0], [0, 1]]

        if self._is_new_game(state, side):
            self._start_game()
        self.last_side = side
        self.plies += 1

        ki = state.index(KING) if KING in state else -1
        na = state.count(ATTACKER)
        nd = state.count(DEFENDER)
        h = zobrist_of(state, side)
        self.hist.add(h)

        mv = None
        budget = self._budget(time.perf_counter() - t0)
        # 【低余量兜底】保留时间用于返回合法着法，避免继续消耗固定搜索预算。
        if budget > 0:
            try:
                mv, _depth = self.searcher.search(state, side, ki, na, nd, h,
                                                   budget, self.hist)
            except Exception:
                mv = None

        if mv is None:
            legal = gen_moves(state, side)
            mv = legal[0] if legal else None

        if mv is None:
            self.last_state = state
            self.remaining = max(0.0, self.remaining - (time.perf_counter() - t0))
            return [[0, 0], [0, 0]]

        child, _, _, _, ch = apply_move_full(state, mv, side, ki, na, nd, h)
        self.hist.add(ch)
        self.last_state = child
        result = state_to_move(mv)
        self.remaining = max(0.0, self.remaining - (time.perf_counter() - t0))
        return result

    def play_attacker(self, board):
        return self._play(board, ATTACKER)

    def play_defender(self, board):
        return self._play(board, DEFENDER)
