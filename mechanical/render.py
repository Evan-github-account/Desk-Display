"""Render STEP shapes to PNG with matplotlib (shaded, no OpenGL needed).

    python render.py <file.step> <out.png> [--views iso,front,side,back]
"""
import sys

import cadquery as cq
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

VIEWS = {  # (elev, azim) with Y up mapped to plot Z
    "iso": (20, -55), "front": (0, -90), "side": (0, 0), "back": (20, 125), "top": (89, -90),
}


def tessellate(shape, tol=0.3):
    verts, tris = [], []
    for solid in shape.Solids() if hasattr(shape, "Solids") else [shape]:
        v, t = solid.tessellate(tol, 0.3)
        off = len(verts)
        verts += [(p.x, p.y, p.z) for p in v]
        tris += [(a + off, b + off, c + off) for a, b, c in t]
    return np.array(verts), np.array(tris)


def render(shape, out, views=("iso", "front", "side"), title="", color=(0.85, 0.86, 0.88)):
    V, T = tessellate(shape)
    P = V[:, [0, 2, 1]]                 # model Y-up -> plot Z-up (plot Y = model Z)
    P[:, 1] *= -1                       # model +Z (front) -> toward the "front" camera
    tri = P[T]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    fig = plt.figure(figsize=(5 * len(views), 5), dpi=110)
    lo, hi = P.min(0), P.max(0)
    c, r = (lo + hi) / 2, (hi - lo).max() / 2
    for i, vname in enumerate(views):
        elev, azim = VIEWS[vname]
        ax = fig.add_subplot(1, len(views), i + 1, projection="3d")
        e, a = np.radians(elev), np.radians(azim)
        cam = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
        light = cam + np.array([0.3, 0.2, 0.6])
        light /= np.linalg.norm(light)
        shade = 0.35 + 0.65 * np.abs(n @ light)
        cols = np.clip(np.outer(shade, color), 0, 1)
        ax.add_collection3d(Poly3DCollection(tri, facecolors=cols, edgecolors="none"))
        ax.set_xlim(c[0] - r, c[0] + r)
        ax.set_ylim(c[1] - r, c[1] + r)
        ax.set_zlim(c[2] - r, c[2] + r)
        ax.set_box_aspect((1, 1, 1))
        ax.view_init(elev, azim)
        ax.set_proj_type("ortho")
        ax.axis("off")
        ax.set_title(vname, fontsize=10)
    if title:
        fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


if __name__ == "__main__":
    shp = cq.importers.importStep(sys.argv[1]).val()
    views = sys.argv[sys.argv.index("--views") + 1].split(",") if "--views" in sys.argv else ("iso", "front", "side")
    bb = shp.BoundingBox()
    print(f"bbox X {bb.xmin:.1f}..{bb.xmax:.1f} ({bb.xlen:.1f})  Y {bb.ymin:.1f}..{bb.ymax:.1f} ({bb.ylen:.1f})  "
          f"Z {bb.zmin:.1f}..{bb.zmax:.1f} ({bb.zlen:.1f})")
    render(shp, sys.argv[2], views)
