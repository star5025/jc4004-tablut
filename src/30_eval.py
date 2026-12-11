# ============================================================ 30_eval


def features(state, ki, na, nd):
    """Return the fixed-length feature tuple; the order is a contract.

    Reordering these invalidates any self-play data already collected.

    0 edge  distance from the king to its nearest edge (attacker wants it large)
    1 ring1 attackers adjacent to the king
    2 ring2 attackers on the second ring
    3 kmob  number of squares the king can move to (defender wants it large)
    4 supp  defenders adjacent to the king
    5 lane  clear straight lanes from the king to an edge
    6 capture_threat  1 if an attacker has a legal immediate king capture, else 0
    """
    r, c = divmod(ki, SIZE)
    edge = min(r, c, SIZE - 1 - r, SIZE - 1 - c)

    ring1 = 0
    supp = 0
    for q in NB[ki]:
        v = state[q]
        if v == ATTACKER:
            ring1 += 1
        elif v == DEFENDER:
            supp += 1

    ring2 = 0
    for q in RING2[ki]:
        if state[q] == ATTACKER:
            ring2 += 1

    kmob = 0
    lane = 0
    for line in RAYS[ki]:
        clear = 1
        for t in line:
            v = state[t]
            if v == EMPTY:
                kmob += 1
            elif v != CASTLE:
                clear = 0
                break
        lane += clear

    # 【一步逃生】王未到边缘时，完整畅通的射线意味着存在一步合法到边缘的着法。
    # lane 已由移动规则检测，不只是看王离边缘有多近。
    capture_threat = int(can_capture_king(state, ki))
    return edge, ring1, ring2, kmob, supp, lane, capture_threat


def evaluate(state, ki, na, nd, side):
    """Static score from `side`'s point of view, on a single scale."""
    if ki < 0:
        return 10000 if side == ATTACKER else -10000

    edge, ring1, ring2, kmob, supp, lane, capture_threat = features(state, ki, na, nd)

    s = (W_EDGE * edge
         + W_RING1 * ring1
         + W_RING2 * ring2
         - W_KMOD * kmob
         + W_NA * na
         - W_ND * nd
         - W_SUPP * supp
         - W_LANE * lane
         + W_CAPTURE_THREAT * capture_threat)

    value = s if side == ATTACKER else -s
    # 【轮次影响】同一棋盘轮到不同一方走，谁能先执行获胜招可能不同。
    # 这是威胁评分：对方可能通过封路、逃离或吃子解除威胁，搜索继续验证应对。
    # 已经结束的胜负在搜索中先由 terminal_value 判断，不在这里直接宣告胜负。
    if (side == ATTACKER and capture_threat) or (side == DEFENDER and lane > 0):
        value += W_WIN_NEXT_MOVE
    return value


def evaluate_plain(state, side):
    """Compatibility entry point that derives ki/na/nd itself."""
    ki = state.index(KING) if KING in state else -1
    return evaluate(state, ki, state.count(ATTACKER), state.count(DEFENDER), side)
