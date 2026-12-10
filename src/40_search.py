# ============================================================ 40_search


class SearchTimeout(TimeoutError):
    """Internal signal that the search exhausted its time or node budget."""


class Searcher:
    """Iterative-deepening negamax with alpha-beta, a transposition table,
    killer moves and a history heuristic."""

    def __init__(self):
        # 【置换表】只保存 哈希 -> 最佳着法，作为排序提示，不复用分数或分数边界。
        # 同一棋盘在不同真实历史/搜索路径下，后续可能重复判和，因此分数不一定相同。
        self.tt = {}
        self.nodes = 0
        self.deadline = 0.0
        self.path = set()
        self.game_hist = frozenset()
        self.killer = [[-1, -1] for _ in range(MAX_DEPTH + 4)]
        self.hist = [0] * (CELLS * CELLS)

    # ------------------------------------------------------------ internals
    def negamax(self, state, depth, alpha, beta, side, ki, na, nd, h, ply):
        self.nodes += 1
        if not (self.nodes & 127):
            if time.perf_counter() > self.deadline or self.nodes > NODE_LIMIT:
                raise SearchTimeout
            if len(self.tt) > TT_LIMIT:
                self.tt.clear()

        tv = terminal_value(side, ki, na, ply)
        if tv is not None:
            return tv
        if depth <= 0:
            # 【终局优先】深度耗尽也要识别无合法着法的和棋，然后才估计未结束的局面。
            # 只检查是否存在一招，避免为叶节点构造全部着法；已发生的胜负仍优先。
            if not has_legal_move(state, side):
                return 0
            return evaluate(state, ki, na, nd, side)

        tt = self.tt
        # 【安全复用】历史不同也可以先试旧最佳招，但必须按本次历史重新搜索评分。
        # 下方仅在合法着法列表中匹配提示；缓存不会直接返回结果或收紧 alpha/beta。
        tt_move = tt.get(h, -1)

        moves = gen_moves(state, side)
        if not moves:
            return 0

        enemy = 'DK' if side == ATTACKER else 'A'
        nb = NB
        killer = self.killer[ply]
        k1 = killer[0]
        k2 = killer[1]
        hist = self.hist
        scored = []
        sap = scored.append
        for mv in moves:
            if mv == tt_move:
                sap((1 << 30, mv))
            elif mv == k1:
                sap((1 << 29, mv))
            elif mv == k2:
                sap((1 << 28, mv))
            else:
                b = 0
                for q in nb[mv[1]]:
                    if state[q] in enemy:
                        b += 1
                sap(((b << 20) + hist[mv[0] * CELLS + mv[1]], mv))
        scored.sort(reverse=True)

        best = -INF
        best_mv = -1
        nxt = DEFENDER if side == ATTACKER else ATTACKER
        path = self.path
        ghist = self.game_hist

        for _, mv in scored:
            child, cki, cna, cnd, ch = apply_move_full(state, mv, side, ki, na, nd, h)
            if ch in ghist or ch in path:
                val = 0
            else:
                path.add(ch)
                # 【异常恢复】超时或错误退出递归时也移除假想局面，避免残留路径污染。
                try:
                    val = -self.negamax(child, depth - 1, -beta, -alpha, nxt, cki, cna, cnd, ch, ply + 1)
                finally:
                    path.discard(ch)

            if val > best:
                best = val
                best_mv = mv
            if best > alpha:
                alpha = best
                if alpha >= beta:
                    if mv != k1:
                        killer[1] = k1
                        killer[0] = mv
                    hist[mv[0] * CELLS + mv[1]] += depth * depth
                    break

        # 【着法排序加速】不缓存历史相关分数，也避免复用未经归一化的 WIN-ply 分数。
        tt[h] = best_mv
        return best

    def _root_order(self, state, moves, side, prev):
        enemy = 'DK' if side == ATTACKER else 'A'
        nb = NB
        scored = []
        sap = scored.append
        for mv in moves:
            if mv == prev:
                sap((1 << 30, mv))
                continue
            b = 0
            for q in nb[mv[1]]:
                if state[q] in enemy:
                    b += 1
            sap((b, mv))
        scored.sort(reverse=True)
        return [mv for _, mv in scored]

    # ------------------------------------------------------------ public
    def search(self, state, side, ki, na, nd, h, budget, game_hist):
        """Return (best_move, depth_completed). On timeout, the last finished depth is returned."""
        self.deadline = time.perf_counter() + budget
        self.nodes = 0
        self.path = set()
        self.game_hist = game_hist
        self.killer = [[-1, -1] for _ in range(MAX_DEPTH + 4)]
        if len(self.tt) > TT_LIMIT:
            self.tt.clear()

        moves = gen_moves(state, side)
        if not moves:
            return None, 0

        best_move = moves[0]
        best_val = -INF
        depth_done = 0
        prev = best_move
        nxt = _other(side)

        for depth in range(1, MAX_DEPTH + 1):
            alpha = -INF
            beta = INF
            cur_best = None
            cur_val = -INF
            try:
                for mv in self._root_order(state, moves, side, prev):
                    child, cki, cna, cnd, ch = apply_move_full(state, mv, side, ki, na, nd, h)
                    if ch in game_hist or ch in self.path:
                        val = 0
                    else:
                        self.path.add(ch)
                        try:
                            val = -self.negamax(child, depth - 1, -beta, -alpha, nxt, cki, cna, cnd, ch, 1)
                        finally:
                            self.path.discard(ch)
                    if cur_best is None or val > cur_val:
                        cur_val = val
                        cur_best = mv
                    if val > alpha:
                        alpha = val
            # 只处理本搜索器主动发出的预算中断，其他故障交给 Player 记录并兜底。
            except SearchTimeout:
                break

            best_move = cur_best
            best_val = cur_val
            depth_done = depth
            prev = cur_best
            if best_val > WIN - 1000 or best_val < -WIN + 1000:
                break

        return best_move, depth_done
