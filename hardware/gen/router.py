"""Small two-layer grid router (pure Python + numpy), used by gen_pcb.py.

Model
  * Copper is rasterised onto a 0.05 mm grid per routing layer (0 = F.Cu, 1 = B.Cu):
    own[layer][iy, ix] = net id (0 = free). Pads, tracks and vias of every net are drawn
    conservatively (every cell the copper touches).
  * To route net N with half-width hw and clearance c, every cell within
    r = round((hw + c) / g) cells (Chebyshev) of foreign copper is blocked. A centre line
    on free cells then keeps >= c to foreign copper (see clearance note in block_mask).
  * A* over (layer, cell) with 8-neighbour moves, a via move between layers, a small
    bend penalty and a weighted octile heuristic. Paths are string-pulled (any-angle
    shortcuts that stay on free cells) before they are written back as tracks.

The board-level policy (which nets, order, widths, fanout to the planes) lives in gen_pcb.py.
"""
import heapq
import math

import numpy as np

F, B = 0, 1


class Grid:
    def __init__(self, x0, y0, x1, y1, g=0.05):
        self.g = g
        self.x0, self.y0 = x0, y0
        self.W = int(math.ceil((x1 - x0) / g)) + 1
        self.H = int(math.ceil((y1 - y0) / g)) + 1
        self.own = np.zeros((2, self.H, self.W), np.int16)
        self.core = np.zeros((2, self.H, self.W), np.int16)   # cells whose centre is inside the copper
        self.inside = np.zeros((self.H, self.W), bool)    # cell centre inside the board outline
        self.no_track = np.zeros((2, self.H, self.W), bool)  # layer-specific keep-outs
        self.no_via = np.zeros((self.H, self.W), bool)

    # ---------------------------------------------------------------- coordinates
    def ix(self, x):
        return int(round((x - self.x0) / self.g))

    def iy(self, y):
        return int(round((y - self.y0) / self.g))

    def xy(self, ix, iy):
        return self.x0 + ix * self.g, self.y0 + iy * self.g

    def _span(self, a, b, n):
        i0 = max(0, int(math.floor((a - self.x0 if n == self.W else a - self.y0) / self.g)))
        i1 = min(n - 1, int(math.ceil((b - self.x0 if n == self.W else b - self.y0) / self.g)))
        return i0, i1

    # ---------------------------------------------------------------- rasterisers (conservative)
    def rect_cells(self, x0, y0, x1, y1, grow=0.0):
        """Index box of cells whose area touches the rectangle (+grow)."""
        g = self.g
        ia = max(0, int(math.floor((x0 - grow - self.x0) / g + 0.5)))
        ib = min(self.W - 1, int(math.ceil((x1 + grow - self.x0) / g - 0.5)))
        ja = max(0, int(math.floor((y0 - grow - self.y0) / g + 0.5)))
        jb = min(self.H - 1, int(math.ceil((y1 + grow - self.y0) / g - 0.5)))
        return ia, ib, ja, jb

    def mark_rect(self, arr, x0, y0, x1, y1, val, grow=0.0):
        ia, ib, ja, jb = self.rect_cells(x0, y0, x1, y1, grow)
        if ia <= ib and ja <= jb:
            arr[ja:jb + 1, ia:ib + 1] = val

    def seg_mask(self, a, b, half):
        """(ja, ia, mask) of cells whose centre lies within half + g/2 of segment a-b."""
        (ax, ay), (bx, by) = a, b
        r = half + self.g * 0.5
        ia, ib, ja, jb = self.rect_cells(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by), r)
        if ia > ib or ja > jb:
            return ja, ia, np.zeros((0, 0), bool)
        xs = self.x0 + np.arange(ia, ib + 1) * self.g
        ys = self.y0 + np.arange(ja, jb + 1) * self.g
        X, Y = np.meshgrid(xs, ys)
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        if L2 < 1e-12:
            d2 = (X - ax) ** 2 + (Y - ay) ** 2
        else:
            t = np.clip(((X - ax) * dx + (Y - ay) * dy) / L2, 0, 1)
            d2 = (X - (ax + t * dx)) ** 2 + (Y - (ay + t * dy)) ** 2
        return ja, ia, d2 <= r * r

    def mark_seg(self, layer, a, b, half, net):
        ja, ia, m = self.seg_mask(a, b, half)
        if m.size:
            sub = self.own[layer, ja:ja + m.shape[0], ia:ia + m.shape[1]]
            sub[m] = net
        return ja, ia, m

    def mark_circle(self, layer, c, rad, net):
        return self.mark_seg(layer, c, c, rad, net)

    # ---------------------------------------------------------------- masks
    @staticmethod
    def dilate(m, r):
        """Square (Chebyshev) dilation by r cells, numpy only."""
        if r <= 0:
            return m.copy()
        out = m.copy()
        for s in range(1, r + 1):          # rows
            out[s:, :] |= m[:-s, :]
            out[:-s, :] |= m[s:, :]
        m2 = out.copy()
        for s in range(1, r + 1):          # columns
            out[:, s:] |= m2[:, :-s]
            out[:, :-s] |= m2[:, s:]
        return out

    def block_mask(self, net, hw, clr, edge_clr):
        """Blocked cells for a centre line of half-width hw, per layer.
        Clearance note: a free centre cell is >= (r+1) cells from any foreign copper cell
        centre, so >= r*g from the copper itself (copper is marked conservatively)."""
        r = int(round((hw + clr) / self.g))
        re = int(math.ceil((hw + edge_clr) / self.g))
        outside = self.dilate(~self.inside, re)
        blk = []
        for L in (F, B):
            foreign = (self.own[L] != 0) & (self.own[L] != net)
            blk.append(self.dilate(foreign, r) | outside | self.no_track[L])
        return blk

    def via_mask(self, net, via_r, clr, edge_clr, blk_extra=None):
        r = int(round((via_r + clr) / self.g))
        re = int(math.ceil((via_r + edge_clr) / self.g))
        bad = self.dilate(~self.inside, re) | self.no_via
        for L in (F, B):
            foreign = (self.own[L] != 0) & (self.own[L] != net)
            bad |= self.dilate(foreign, r)
        if blk_extra is not None:
            bad |= blk_extra
        return ~bad


# ---------------------------------------------------------------- search
DIRS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]


def astar(grid, blk, via_ok, sources, goal, goal_box=None, via_cost=30.0, bend=0.4,
          layer_cost=(1.0, 1.0), max_expand=4_000_000, weight=1.25):
    """sources: iterable of (L, ix, iy). goal(L, ix, iy) -> bool.
    goal_box: (ia, ib, ja, jb) cell bbox of the goal for the heuristic (None = Dijkstra).
    Returns the list of (L, ix, iy) from a source to the goal, or None."""
    W, H = grid.W, grid.H
    N = W * H
    fb = [blk[0].ravel().tobytes(), blk[1].ravel().tobytes()]
    vb = via_ok.ravel().tobytes() if via_ok is not None else None

    def h(ix, iy):
        if goal_box is None:
            return 0.0
        ia, ib, ja, jb = goal_box
        dx = ia - ix if ix < ia else (ix - ib if ix > ib else 0)
        dy = ja - iy if iy < ja else (iy - jb if iy > jb else 0)
        return weight * (max(dx, dy) + 0.4142 * min(dx, dy))

    openq = []
    best = {}
    parent = {}
    for (L, ix, iy) in sources:
        k = L * N + iy * W + ix
        if fb[L][iy * W + ix]:
            continue
        best[k * 9 + 8] = 0.0                 # direction 8 = "no direction yet"
        heapq.heappush(openq, (h(ix, iy), 0.0, k * 9 + 8))
    if not openq:
        return None
    expanded = 0
    while openq:
        f, gc, s = heapq.heappop(openq)
        if best.get(s, 1e18) < gc - 1e-9:
            continue
        k, d0 = divmod(s, 9)
        L, idx = divmod(k, N)
        iy, ix = divmod(idx, W)
        if goal(L, ix, iy):
            path = [(L, ix, iy)]
            while s in parent:
                s = parent[s]
                k2 = s // 9
                L2, idx2 = divmod(k2, N)
                iy2, ix2 = divmod(idx2, W)
                path.append((L2, ix2, iy2))
            path.reverse()
            return path
        expanded += 1
        if expanded > max_expand:
            return None
        lc = layer_cost[L]
        row = fb[L]
        for d, (dx, dy, c) in enumerate(DIRS):
            nx, ny = ix + dx, iy + dy
            if nx < 0 or ny < 0 or nx >= W or ny >= H:
                continue
            ni = ny * W + nx
            if row[ni]:
                continue
            ng = gc + c * lc + (bend if (d0 != 8 and d0 != d) else 0.0)
            ns = (L * N + ni) * 9 + d
            if ng < best.get(ns, 1e18) - 1e-9:
                best[ns] = ng
                parent[ns] = s
                heapq.heappush(openq, (ng + h(nx, ny), ng, ns))
        # via
        if vb is not None and vb[idx]:
            L2 = 1 - L
            if not fb[L2][idx]:
                ng = gc + via_cost
                ns = (L2 * N + idx) * 9 + 8
                if ng < best.get(ns, 1e18) - 1e-9:
                    best[ns] = ng
                    parent[ns] = s
                    heapq.heappush(openq, (ng + h(ix, iy), ng, ns))
    return None


def line_free(blk_layer, a, b):
    """True if every cell on the straight centre line a->b (cells) is free."""
    (x0, y0), (x1, y1) = a, b
    n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
    for i in range(n + 1):
        t = i / n
        x = int(round(x0 + (x1 - x0) * t))
        y = int(round(y0 + (y1 - y0) * t))
        if blk_layer[y, x]:
            return False
    return True


def to_segments(path, blk):
    """Grid path -> [('seg', L, (ix,iy), (ix,iy)) | ('via', (ix,iy))], string-pulled per layer run."""
    out = []
    run = [path[0]]
    runs = []
    for p in path[1:]:
        if p[0] != run[-1][0]:
            runs.append(run)
            run = [p]
        else:
            run.append(p)
    runs.append(run)
    for ri, run in enumerate(runs):
        L = run[0][0]
        raw = [(p[1], p[2]) for p in run]
        pts = [raw[0]]                        # keep only the turn points
        for k in range(1, len(raw) - 1):
            (ax, ay), (bx, by), (cx, cy) = raw[k - 1], raw[k], raw[k + 1]
            if (bx - ax, by - ay) != (cx - bx, cy - by):
                pts.append(raw[k])
        if len(raw) > 1:
            pts.append(raw[-1])
        # string pulling
        keep = [pts[0]]
        i = 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1 and not line_free(blk[L], pts[i], pts[j]):
                j -= 1
            keep.append(pts[j])
            i = j
        for a, b in zip(keep, keep[1:]):
            if a != b:
                out.append(("seg", L, a, b))
        if ri < len(runs) - 1:
            out.append(("via", pts[-1]))
    return out
