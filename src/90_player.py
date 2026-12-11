# ============================================================ 90_player


# 【对局边界】裁判从固定布局开始，攻方先走。守方第一次收到的是攻方走一招后的棋盘。
# 预计算守方候选开局；候选局面也可能在同局首次出现，重置前必须验证合法衔接。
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
      3. diagnose search failures and return a legal fallback on valid boards
    Rules, search and evaluation decisions all sit below this layer.
    """

    def __init__(self):
        self.searcher = Searcher()
        self.remaining = TIME_LIMIT
        self.hist = set()
        self.plies = 0
        self.last_state = None
        self.last_side = None
        self.search_errors = 0
        self.last_search_error = None

    # ------------------------------------------------------------ game state
    def _start_game(self):
        self.remaining = TIME_LIMIT
        self.hist = set()
        self.plies = 0
        self.searcher = Searcher()
        self.last_state = None
        self.last_side = None
        self.search_errors = 0
        self.last_search_error = None

    def _is_new_game(self, state, side):
        """Recognise starts while prioritising legal same-game continuations.

        Custom starting positions require a fresh Player: the board-only interface
        cannot identify every game boundary. An ambiguous legal continuation keeps
        the current clock and history instead of granting a fresh time budget.
        """
        if self.last_state is None or side != self.last_side:
            return True
        # 标准初始棋盘在本局一定已出现；攻方再次收到它意味着一局已结束。
        if side == ATTACKER:
            return state == INITIAL_STATE
        if state not in DEFENDER_OPENINGS:
            return False
        # 本局已出现过的同方局面会被裁判判和；上一手已获胜的局面也无法继续。
        if zobrist_of(state, side) in self.hist or game_result(self.last_state, ATTACKER) is not None:
            return True
        # 【守方连续性】只在疑似开局时检查：当前盘面能否由上一手之后的盘面，
        # 经攻方一步合法走棋（含吃子）得到？能衔接就保留本局时间和历史。
        for move in gen_moves(self.last_state, ATTACKER):
            child, _alive = apply_move(self.last_state, move, ATTACKER)
            if child == state:
                return False
        return True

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
            if len(board) != SIZE or any(len(row) != SIZE for row in board):
                raise ValueError('Expected a 9x9 board')
            state = tuple(ch for row in board for ch in row)
            if any(piece not in CODE for piece in state):
                raise ValueError('Board contains an unknown piece code')
        except Exception:
            # 输入损坏时无法保证合法着法，输出具体原因并保留异常供调用者定位。
            print('[Tablut] invalid board, side=%s' % side, file=sys.stderr)
            traceback.print_exc()
            raise

        if self._is_new_game(state, side):
            self._start_game()
            # 【初始历史】守方第一次接手时，攻方初始局面已经被裁判计入重复历史。
            # 仅在识别为标准开局时补入，任意自定义残局无法据此推断此前历史。
            if state == INITIAL_STATE or (side == DEFENDER and state in DEFENDER_OPENINGS):
                self.hist.add(zobrist_of(INITIAL_STATE, ATTACKER))
        self.last_side = side
        self.plies += 1

        ki = state.index(KING) if KING in state else -1
        na = state.count(ATTACKER)
        nd = state.count(DEFENDER)
        h = zobrist_of(state, side)
        self.hist.add(h)

        # 【容错】先准备合法招。搜索失败、空结果或非法结果都可以使用同一份兜底。
        legal = gen_moves(state, side)
        mv = legal[0] if legal else None
        budget = self._budget(time.perf_counter() - t0)
        # 【低余量兜底】保留时间用于返回合法着法，避免继续消耗固定搜索预算。
        if budget > 0 and legal:
            try:
                candidate, _depth = self.searcher.search(state, side, ki, na, nd, h,
                                                          budget, self.hist)
                if candidate not in legal:
                    raise ValueError('Search returned an illegal move: %r' % (candidate,))
                mv = candidate
            except Exception as error:
                # 【故障诊断】stderr 保留调用栈，计数便于测试发现“悄悄一直用兜底”的情况。
                self.search_errors += 1
                self.last_search_error = '%s: %s' % (type(error).__name__, error)
                print('[Tablut] search failed, side=%s, own_move=%d; using legal fallback'
                      % (side, self.plies), file=sys.stderr)
                traceback.print_exc()
                # 丢弃可能被异常中断的搜索缓存，下一手使用干净的搜索器；本局历史和时钟保留。
                self.searcher = Searcher()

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
