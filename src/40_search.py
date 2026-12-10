# ============================================================ 40_search


class Searcher:
    """Iterative-deepening negamax with alpha-beta, a transposition table,
    killer moves and a history heuristic."""

    def __init__(self):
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
            if time.time() > self.deadline or self.nodes > NODE_LIMIT:
                raise TimeoutError
            if len(self.tt) > TT_LIMIT:
                self.tt.clear()

        tv = terminal_value(side, ki, na, ply)
        if tv is not None:
            return tv
        if depth <= 0:
            return evaluate(state, ki, na, nd, side)

        tt = self.tt
        ent = tt.get(h)
        tt_move = -1
        if ent is not None:
            d, flag, val, mv = ent
            tt_move = mv
            if d >= depth:
                if flag == 0:
                    return val
                if flag == 1:
                    if val > alpha:
                        alpha = val
                elif val < beta:
                    beta = val
                if alpha >= beta:
                    return val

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
        a0 = alpha
        nxt = DEFENDER if side == ATTACKER else ATTACKER
        path = self.path
        ghist = self.game_hist

        for _, mv in scored:
            child, cki, cna, cnd, ch = apply_move_full(state, mv, side, ki, na, nd, h)
            if ch in ghist or ch in path:
                val = 0
            else:
                path.add(ch)
                val = -self.negamax(child, depth - 1, -beta, -alpha, nxt, cki, cna, cnd, ch, ply + 1)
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

        if best <= a0:
            flag = 2
        elif best >= beta:
            flag = 1
        else:
            flag = 0
        tt[h] = (depth, flag, best, best_mv)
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
        self.deadline = time.time() + budget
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
                        val = -self.negamax(child, depth - 1, -beta, -alpha, nxt, cki, cna, cnd, ch, 1)
                        self.path.discard(ch)
                    if cur_best is None or val > cur_val:
                        cur_val = val
                        cur_best = mv
                    if val > alpha:
                        alpha = val
            except TimeoutError:
                break

            best_move = cur_best
            best_val = cur_val
            depth_done = depth
            prev = cur_best
            if best_val > WIN - 1000 or best_val < -WIN + 1000:
                break

        return best_move, depth_done
