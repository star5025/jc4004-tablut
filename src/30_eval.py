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

    return edge, ring1, ring2, kmob, supp, lane


def evaluate(state, ki, na, nd, side):
    """Static score from `side`'s point of view, on a single scale."""
    if ki < 0:
        return 10000 if side == ATTACKER else -10000

    edge, ring1, ring2, kmob, supp, lane = features(state, ki, na, nd)

    s = (W_EDGE * edge
         + W_RING1 * ring1
         + W_RING2 * ring2
         - W_KMOD * kmob
         + W_NA * na
         - W_ND * nd
         - W_SUPP * supp
         - W_LANE * lane)

    return s if side == ATTACKER else -s


def evaluate_plain(state, side):
    """Compatibility entry point that derives ki/na/nd itself."""
    ki = state.index(KING) if KING in state else -1
    return evaluate(state, ki, state.count(ATTACKER), state.count(DEFENDER), side)
