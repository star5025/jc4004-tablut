# -*- coding: utf-8 -*-
"""
Tablut bot — skeleton (v0.1)
JC4004 Computational Intelligence, group assignment.

只依赖 Python 标准库（time / math），不引入任何外部依赖，
避免违反 "the bot MUST NOT use any additional external libraries"。

结构
    Board           : 9x9 扁平元组，长度 81，index = row*9 + col
    gen_moves       : 生成某方全部合法走子
    apply_move      : 走一步（含吃子），与框架 Tablut.test_captures 逐条对齐
    evaluate        : 攻/守两套特征加权
    search          : 迭代加深 negamax + alpha-beta + 时间检查
    Player          : 框架要求的接口类
"""

import time

# ---------------------------------------------------------------- 常量
SIZE = 9
CELLS = SIZE * SIZE
CENTER = 4 * SIZE + 4          # (4,4) 王座

EMPTY = '.'
ATTACKER = 'A'
DEFENDER = 'D'
KING = 'K'
CASTLE = 'X'                   # 王离开后留下的空王座

DIRS = ((-1, 0), (0, -1), (1, 0), (0, 1))

WIN = 100000
INF = 10 ** 9

TIME_LIMIT = 60.0              # 框架给每方每局 60 秒
SAFETY = 3.0                   # 预留余量，绝不踩线


# ---------------------------------------------------------------- 基础工具
def board_to_state(board):
    """9x9 的 list of list -> 长度 81 的字符串元组"""
    return tuple(ch for row in board for ch in row)   # 81 个字符


def state_to_move(mv):
    i, j = mv
    return [[i // SIZE, i % SIZE], [j // SIZE, j % SIZE]]


def inside(r, c):
    return 0 <= r < SIZE and 0 <= c < SIZE


# ---------------------------------------------------------------- 走子生成
def gen_moves(state, side):
    """
    生成 (from_index, to_index) 列表。
    规则：
      · 横竖直线移动，距离不限
      · 不能越过任何棋子；可以越过空王座 X
      · 落点必须是 '.'（不能落在 X 上，也不能落在棋子上）
    """
    moves = []
    for i, ch in enumerate(state):
        if side == ATTACKER:
            if ch != ATTACKER:
                continue
        else:
            if ch != DEFENDER and ch != KING:
                continue

        r, c = divmod(i, SIZE)
        for dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            while inside(nr, nc):
                j = nr * SIZE + nc
                v = state[j]
                if v == EMPTY:
                    moves.append((i, j))
                elif v != CASTLE:      # 撞到棋子，本方向到此为止
                    break
                # v == CASTLE：可穿过，但不可停留，继续往前
                nr += dr
                nc += dc
    return moves


# ---------------------------------------------------------------- 走子执行
def apply_move(state, mv, side):
    """
    返回 (new_state, king_alive)。
    吃子逻辑与 Tablut.test_captures 完全一致：
      · 依次检查落子点的四个方向（顺序相同，因为会就地修改棋盘）
      · X（空王座）对双方都算"敌对"，可作夹击的一端
      · 王在城内或紧邻城：须四面合围（X 计入攻方）
      · 王不在城内也不邻城：两子夹击即可
      · 特殊：王在城内、三面被攻方围住，第四面是守方 -> 该守方被吃
    """
    lst = list(state)
    src, dst = mv
    piece = lst[src]

    # 起点：若从王座离开，留下 X
    lst[src] = CASTLE if src == CENTER else EMPTY
    lst[dst] = piece

    tr, tc = divmod(dst, SIZE)

    for dr, dc in DIRS:
        r1, c1 = tr + dr, tc + dc
        r2, c2 = tr + 2 * dr, tc + 2 * dc
        if not inside(r2, c2):
            continue

        adj = lst[r1 * SIZE + c1]
        beyond = lst[r2 * SIZE + c2]

        # 守方（含王）吃攻方
        if piece == DEFENDER or piece == KING:
            if adj == ATTACKER and (beyond == DEFENDER or beyond == KING or beyond == CASTLE):
                lst[r1 * SIZE + c1] = EMPTY

        # 攻方吃子
        if piece == ATTACKER:
            if adj == DEFENDER:
                if beyond == ATTACKER or beyond == CASTLE:
                    lst[r1 * SIZE + c1] = EMPTY
                elif beyond == KING and r2 == 4 and c2 == 4:
                    # 王在城内，三面攻方 + 一面守方 -> 吃那个守方
                    n = 0
                    for dr2, dc2 in DIRS:
                        if lst[(4 + dr2) * SIZE + (4 + dc2)] == ATTACKER:
                            n += 1
                    if n == 3:
                        lst[r1 * SIZE + c1] = EMPTY

            elif adj == KING:
                in_or_near_castle = (r1 == 4 and 2 < c1 < 6) or (c1 == 4 and 2 < r1 < 6)
                if not in_or_near_castle:
                    if beyond == ATTACKER:
                        lst[r1 * SIZE + c1] = EMPTY
                else:
                    n = 0
                    for dr2, dc2 in DIRS:
                        v = lst[(r1 + dr2) * SIZE + (c1 + dc2)]
                        if v == ATTACKER or v == CASTLE:
                            n += 1
                    if n == 4:
                        lst[r1 * SIZE + c1] = EMPTY

    new_state = tuple(lst)
    return new_state, (KING in new_state)


def king_on_edge(state):
    for i, ch in enumerate(state):
        if ch == KING:
            r, c = divmod(i, SIZE)
            return r == 0 or r == SIZE - 1 or c == 0 or c == SIZE - 1
    return False


def game_result(state, side_to_move):
    """
    返回值（从 side_to_move 视角）：
        WIN / -WIN / 0(和，交给上层判断) / None(未结束)
    """
    if KING not in state:
        return WIN if side_to_move == ATTACKER else -WIN
    if king_on_edge(state):
        return -WIN if side_to_move == ATTACKER else WIN
    if state.count(ATTACKER) <= 1:
        return -WIN if side_to_move == ATTACKER else WIN
    return None


# ---------------------------------------------------------------- 评估
def _king_index(state):
    return state.index(KING) if KING in state else -1


def evaluate(state, side):
    """
    攻方为正、守方为负，统一量纲 ±10000。
    特征（可替换为学习权重）：
      · 王到最近边缘的距离（攻方希望大，守方希望小）
      · 王四周的攻方子数
      · 王可走格数
      · 双方子力
    """
    ki = _king_index(state)
    if ki < 0:
        return 10000 if side == ATTACKER else -10000

    kr, kc = divmod(ki, SIZE)
    edge_dist = min(kr, kc, SIZE - 1 - kr, SIZE - 1 - kc)

    around_a = 0
    for dr, dc in DIRS:
        r, c = kr + dr, kc + dc
        if inside(r, c) and state[r * SIZE + c] == ATTACKER:
            around_a += 1

    mobility = 0
    for dr, dc in DIRS:
        r, c = kr + dr, kc + dc
        while inside(r, c):
            v = state[r * SIZE + c]
            if v == EMPTY:
                mobility += 1
            elif v != CASTLE:
                break
            r += dr
            c += dc

    n_att = state.count(ATTACKER)
    n_def = state.count(DEFENDER)

    score = (edge_dist * 90          # 王离边缘越远，攻方越好
             + around_a * 130        # 贴身的攻方子
             - mobility * 12         # 王越自由，守方越好
             + n_att * 10
             - n_def * 10)

    base = score if side == ATTACKER else -score
    # 王贴边即守方胜，加权提前感知
    if edge_dist == 1:
        base += -400 if side == ATTACKER else 400
    return base


# ---------------------------------------------------------------- 搜索
class Searcher:
    def __init__(self):
        self.nodes = 0
        self.deadline = 0.0

    def time_up(self):
        return time.time() >= self.deadline

    def negamax(self, state, depth, alpha, beta, side):
        self.nodes += 1
        if self.nodes % 512 == 0 and self.time_up():
            raise TimeoutError

        res = game_result(state, side)
        if res is not None:
            return res - 1 if res > 0 else (res + 1 if res < 0 else 0)
        if depth <= 0:
            return evaluate(state, side)

        moves = gen_moves(state, side)
        if not moves:
            return 0

        best = -INF
        for mv in self._order(state, moves, side):
            child, _ = apply_move(state, mv, side)
            val = -self.negamax(child, depth - 1, -beta, -alpha, _other(side))
            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best

    def _order(self, state, moves, side):
        """吃子优先：落在对手棋子旁边的走子先搜"""
        def key(mv):
            j = mv[1]
            r, c = divmod(j, SIZE)
            bonus = 0
            for dr, dc in DIRS:
                rr, cc = r + dr, c + dc
                if inside(rr, cc):
                    v = state[rr * SIZE + cc]
                    if (side == ATTACKER and v in (DEFENDER, KING)) or \
                       (side != ATTACKER and v == ATTACKER):
                        bonus += 1
            return -bonus
        return sorted(moves, key=key)

    def search(self, state, side, time_budget):
        """迭代加深；返回 (best_move, depth_reached)"""
        self.deadline = time.time() + time_budget
        self.nodes = 0

        legal = gen_moves(state, side)
        if not legal:
            return None, 0
        best = legal[0]
        depth_done = 0
        depth = 1
        while depth <= 8:
            alpha, beta = -INF, INF
            local_best, local_val = best, -INF
            try:
                for mv in self._order(state, legal, side):
                    child, _ = apply_move(state, mv, side)
                    val = -self.negamax(child, depth - 1, -beta, -alpha, _other(side))
                    if val > local_val:
                        local_val, local_best = val, mv
                    if val > alpha:
                        alpha = val
                best, depth_done = local_best, depth
            except TimeoutError:
                break
            if abs(local_val) > WIN - 100:
                break
            depth += 1
        return best, depth_done


def _other(side):
    return DEFENDER if side == ATTACKER else ATTACKER


# ---------------------------------------------------------------- 框架接口
class Player:
    """框架要求的类：只通过 play_attacker / play_defender 交互"""

    def __init__(self):
        self.searcher = Searcher()
        self.remaining = TIME_LIMIT
        self.history = set()        # 本局出现过的局面（用于和棋判断）
        self.last_side = None

    # ------------------------------ 对局状态维护
    def _reset_if_new_game(self, board):
        state = board_to_state(board)
        # 初始局面 + 攻方先走 -> 视为新对局
        if state.count(ATTACKER) == 16 and state.count(DEFENDER) == 8 and state[CENTER] == KING:
            self.history = {state}
            self.remaining = TIME_LIMIT

    def _play(self, board, side):
        t0 = time.time()
        state = board_to_state(board)

        # 兜底：任何异常都必须返回一步合法走子，否则本局判负
        try:
            self._reset_if_new_game(state)
            budget = max(0.05, self.remaining - SAFETY)
            per_move = max(0.05, min(1.2, budget / 14.0))
            mv, _ = self.searcher.search(state, side, per_move)
        except Exception:
            mv = None

        if mv is None:
            legal = gen_moves(state, side)
            mv = legal[0] if legal else (0, 0)

        child, _ = apply_move(state, mv, side)
        if child in self.history:           # 避免主动走向重复（除非劣势）
            if evaluate(state, side) > -2000:
                legal = [m for m in gen_moves(state, side)
                         if apply_move(state, m, side)[0] not in self.history]
                if legal:
                    mv = legal[0]
                    child, _ = apply_move(state, mv, side)

        self.history.add(child)
        self.remaining -= (time.time() - t0)
        return state_to_move(mv)

    def play_attacker(self, board):
        return self._play(board, ATTACKER)

    def play_defender(self, board):
        return self._play(board, DEFENDER)
