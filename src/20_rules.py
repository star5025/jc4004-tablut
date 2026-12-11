# ============================================================ 20_rules


def has_legal_move(state, side):
    """Check for any legal move without allocating the full move list."""
    # 【叶节点判和】找到一招即可返回，减少每个叶节点检查终局的开销。
    # 与 gen_moves 相同：空王座可穿过，但不能落在上面。
    pieces = 'A' if side == ATTACKER else 'DK'
    for square, piece in enumerate(state):
        if piece not in pieces:
            continue
        for line in RAYS[square]:
            for target in line:
                value = state[target]
                if value == EMPTY:
                    return True
                if value != CASTLE:
                    break
    return False


def gen_moves(state, side):
    """Generate every legal move for one side as a list of (from_index, to_index).

    Rules, aligned with the framework's make_move / test_captures:
      - straight lines only, any distance, no jumping over a piece
      - the empty throne X may be crossed but not occupied
      - the destination must be '.' (EMPTY)
    """
    out = []
    ap = out.append
    st = state
    rays = RAYS
    if side == ATTACKER:
        for sq in range(CELLS):
            if st[sq] != ATTACKER:
                continue
            for line in rays[sq]:
                for t in line:
                    v = st[t]
                    if v == EMPTY:
                        ap((sq, t))
                    elif v != CASTLE:
                        break
    else:
        for sq in range(CELLS):
            ch = st[sq]
            if ch != DEFENDER and ch != KING:
                continue
            for line in rays[sq]:
                for t in line:
                    v = st[t]
                    if v == EMPTY:
                        ap((sq, t))
                    elif v != CASTLE:
                        break
    return out


def apply_move_full(state, mv, side, ki, na, nd, h):
    """Play one move and resolve captures.

    Returns (new_state, king_index, n_attacker, n_defender, new_hash).
    new_hash is already switched to the opponent's side to move (SIDE_KEY XORed in).
    The capture branches mirror test_captures in the framework one by one,
    including the four special cases.
    """
    src, dst = mv
    lst = list(state)
    piece = lst[src]
    pc = CODE[piece]
    zb = ZOB

    new_src = CASTLE if src == CENTER else EMPTY
    lst[src] = new_src
    lst[dst] = piece
    h ^= zb[src][pc] ^ zb[src][CODE[new_src]] ^ zb[dst][pc]

    if piece == KING:
        ki = dst

    for n1, n2 in NB2[dst]:
        adj = lst[n1]
        if adj == EMPTY:
            continue
        beyond = lst[n2]
        vic = None

        if piece == ATTACKER:
            if adj == DEFENDER:
                if beyond == ATTACKER or beyond == CASTLE:
                    vic = DEFENDER
                elif beyond == KING and n2 == CENTER:
                    k = 0
                    for q in NB[CENTER]:
                        if lst[q] == ATTACKER:
                            k += 1
                    if k >= 3:
                        vic = DEFENDER
            elif adj == KING:
                r1, c1 = divmod(n1, SIZE)
                if (r1 == 4 and 2 < c1 < 6) or (c1 == 4 and 2 < r1 < 6):
                    k = 0
                    for q in NB[n1]:
                        v2 = lst[q]
                        if v2 == ATTACKER or v2 == CASTLE:
                            k += 1
                    if k == 4:
                        vic = KING
                elif beyond == ATTACKER:
                    vic = KING
        else:
            if adj == ATTACKER and (beyond == DEFENDER or beyond == KING or beyond == CASTLE):
                vic = ATTACKER

        if vic is not None:
            lst[n1] = EMPTY
            h ^= zb[n1][CODE[vic]]
            if vic == ATTACKER:
                na -= 1
            elif vic == DEFENDER:
                nd -= 1
            else:
                ki = -1

    h ^= SIDE_KEY
    return tuple(lst), ki, na, nd, h


def terminal_value(side, ki, na, ply):
    """O(1) terminal check; returns the score from `side`'s point of view, None if the game goes on.

    Order matches the framework's check_if_game_over:
      king gone -> attacker wins; king on an edge -> defender wins; fewer than two
      attackers left -> defender wins.
    `ply` makes a faster win worth more.
    """
    if ki < 0:
        v = WIN - ply
        return v if side == ATTACKER else -v
    r, c = divmod(ki, SIZE)
    if r == 0 or r == SIZE - 1 or c == 0 or c == SIZE - 1:
        v = WIN - ply
        return -v if side == ATTACKER else v
    if na <= 1:
        v = WIN - ply
        return -v if side == ATTACKER else v
    return None


# ------------------------------------------------------------ legacy interface
def apply_move(state, mv, side):
    """Three-argument wrapper returning (new_state, king_alive), for the tool scripts."""
    ki = state.index(KING) if KING in state else -1
    na = state.count(ATTACKER)
    nd = state.count(DEFENDER)
    h = zobrist_of(state, side)
    ns, nki, _, _, _ = apply_move_full(state, mv, side, ki, na, nd, h)
    return ns, nki >= 0


def can_capture_king(state, ki):
    """Whether an attacker has a legal move that captures the king immediately."""
    if ki < 0:
        return False
    row, col = divmod(ki, SIZE)
    if row in (0, SIZE - 1) or col in (0, SIZE - 1):
        return False
    special_capture = ki == CENTER or CENTER in NB[ki]
    for target in NB[ki]:
        if state[target] != EMPTY:
            continue
        # 【便宜的预筛】只有落在王旁边、补齐夹击或包围的位置才可能一步捕王。
        if special_capture:
            if any(state[q] not in (ATTACKER, CASTLE) for q in NB[ki] if q != target):
                continue
        elif state[2 * ki - target] != ATTACKER:
            continue
        # 从落点反向找能直达这里的攻子，空王座可穿过，其他棋子阻挡。
        for line in RAYS[target]:
            for source in line:
                piece = state[source]
                if piece == ATTACKER:
                    # 【复用规则】最终由现有吃子模拟确认，避免另写一套捕王结算。
                    _child, king_alive = apply_move(state, (source, target), ATTACKER)
                    if not king_alive:
                        return True
                if piece not in (EMPTY, CASTLE):
                    break
    return False


def king_on_edge(state):
    for i, ch in enumerate(state):
        if ch == KING:
            r, c = divmod(i, SIZE)
            return r == 0 or r == SIZE - 1 or c == 0 or c == SIZE - 1
    return False


def game_result(state, side_to_move):
    if KING not in state:
        return WIN if side_to_move == ATTACKER else -WIN
    if king_on_edge(state):
        return -WIN if side_to_move == ATTACKER else WIN
    if state.count(ATTACKER) <= 1:
        return -WIN if side_to_move == ATTACKER else WIN
    return None


def _other(side):
    return DEFENDER if side == ATTACKER else ATTACKER
