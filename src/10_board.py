# ============================================================ 10_board

_rng = random.Random(20261210)
# Five keys per square, one for each value in CODE 0..4. The key for an empty square
# (code 0) MUST be 0: otherwise clearing a square leaves a residual term in the
# incremental XOR that the full recomputation cannot reproduce.
ZOB = [[0] + [_rng.getrandbits(63) for _ in range(4)] for _ in range(CELLS)]
SIDE_KEY = _rng.getrandbits(63)

RAYS = []       # RAYS[sq]  = squares along each of the four directions, in DIRS order
NB = []         # NB[sq]    = immediate neighbour in each direction (on-board only)
NB2 = []        # NB2[sq]   = (neighbour, next square) when both are on the board
RING2 = []      # RING2[sq] = squares at Chebyshev distance exactly 2 from sq

for _sq in range(CELLS):
    _r, _c = divmod(_sq, SIZE)
    _rays = []
    _nb = []
    _nb2 = []
    for _dr, _dc in DIRS:
        _line = []
        _rr, _cc = _r + _dr, _c + _dc
        while 0 <= _rr < SIZE and 0 <= _cc < SIZE:
            _line.append(_rr * SIZE + _cc)
            _rr += _dr
            _cc += _dc
        _rays.append(tuple(_line))
        if _line:
            _nb.append(_line[0])
            if len(_line) >= 2:
                _nb2.append((_line[0], _line[1]))
    RAYS.append(tuple(_rays))
    NB.append(tuple(_nb))
    NB2.append(tuple(_nb2))

    _ring = []
    for _t in range(CELLS):
        _tr, _tc = divmod(_t, SIZE)
        if max(abs(_tr - _r), abs(_tc - _c)) == 2:
            _ring.append(_t)
    RING2.append(tuple(_ring))


def board_to_state(board):
    """9x9 list of lists -> flat 81-character tuple, index = row*9 + col."""
    return tuple(ch for row in board for ch in row)


def state_to_move(mv):
    i, j = mv
    return [[i // SIZE, i % SIZE], [j // SIZE, j % SIZE]]


def inside(r, c):
    return 0 <= r < SIZE and 0 <= c < SIZE


def zobrist_of(state, side):
    """Recompute the position hash from scratch, side to move included.

    Used at the root and by the verification scripts only; the search uses the
    incremental hash carried through apply_move_full.
    """
    h = 0
    zb = ZOB
    for i in range(CELLS):
        c = CODE[state[i]]
        if c:
            h ^= zb[i][c]
    if side == DEFENDER:
        h ^= SIDE_KEY
    return h
