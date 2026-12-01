"""PNG previews of the outdoor housing (matplotlib only), so the design can be checked without a slicer.

Writes overview.png (both parts), exploded.png (how it goes together), sections.png (cuts through the
middle) and steps.png (the four assembly steps).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

WHITE = np.array([0.93, 0.93, 0.91])
BASE = np.array([0.80, 0.84, 0.90])
COLS = {"dust sensor": np.array([0.30, 0.50, 0.85]), "sensor plug": np.array([0.55, 0.55, 0.55]),
        "adapter board": np.array([0.15, 0.55, 0.30]), "WiFi board": np.array([0.20, 0.45, 0.25]),
        "jumper wires": np.array([0.85, 0.25, 0.55]), "USB plug": np.array([0.25, 0.25, 0.25]),
        "cable loops": np.array([0.15, 0.15, 0.15])}


def _tris(m):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3]
    return v[np.asarray(mesh.tri_verts)]


def _shade(tris, base, light=(0.35, -0.7, 0.65)):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    k = 0.42 + 0.58 * np.clip(n @ (np.array(light) / np.linalg.norm(light)), 0, 1)
    return np.clip(np.outer(k, base), 0, 1)


def _view(elev, azim):
    e, a = np.radians(elev), np.radians(azim)
    return np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])


def _draw(ax, items, elev, azim, title, lim=None, zoom=1.0, tight=False):
    """items: (manifold or tris, colour, alpha). Back faces are culled; faces drawn far-to-near.
    tight=False keeps the old cube framing (the beacon case scripts import this function)."""
    view = _view(elev, azim)
    all_t, all_c = [], []
    for m, color, alpha in items:
        t = m if isinstance(m, np.ndarray) else _tris(m)
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        t = t[n @ view > 0]
        c = _shade(t, color)
        all_t.append(t)
        all_c.append(np.column_stack([c, np.full(len(t), alpha)]))
    t, c = np.concatenate(all_t), np.concatenate(all_c)
    order = np.argsort(t.mean(axis=1) @ view)
    ax.add_collection3d(Poly3DCollection(t[order], facecolors=c[order], edgecolors="none"))
    lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
    if lim is not None:
        lo, hi = np.array(lim[0]), np.array(lim[1])
    ctr, half = (lo + hi) / 2, (hi - lo) / 2
    if tight:
        half[:2] = half[:2].max()  # same scale on every axis, but no wasted height
    else:
        half[:] = half.max()
    ax.set_xlim(ctr[0] - half[0], ctr[0] + half[0])
    ax.set_ylim(ctr[1] - half[1], ctr[1] + half[1])
    ax.set_zlim(ctr[2] - half[2], ctr[2] + half[2])
    ax.set_box_aspect(tuple(half / half.max()), zoom=zoom)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    ax.set_title(title, fontsize=11)


def render(parts: dict, ghosts: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    cover, base = parts["cover"], parts["base"]
    gh = [(g, COLS[k], 1.0) for k, g in ghosts.items()]

    def draw(*args, zoom=1.1, **kw):
        _draw(*args, zoom=zoom, tight=True, **kw)

    # ---- overview
    fig = plt.figure(figsize=(14, 11), dpi=100)
    draw(fig.add_subplot(221, projection="3d"), [(cover, WHITE, 1), (base, BASE, 1)], 12, -105,
          "Assembled, from the front (white cover, grey base)")
    draw(fig.add_subplot(222, projection="3d"), [(cover, WHITE, 1)], 12, 70,
          "Cover from the wall side: keyholes, strap slots, rails")
    draw(fig.add_subplot(223, projection="3d"), [(base, BASE, 1)] + gh, 32, -60,
          "Base with the parts in (sensor blue, boards green, wires pink, cable black)")
    draw(fig.add_subplot(224, projection="3d"), [(base, BASE, 1)], -55, -100,
         "Base from below: insect grille, cable slot")
    fig.tight_layout()
    fig.savefig(out / "overview.png")
    plt.close(fig)

    # ---- exploded assembly view
    fig = plt.figure(figsize=(7, 13), dpi=100)
    ax = fig.add_subplot(111, projection="3d")
    lift = {"dust sensor": 50, "sensor plug": 50, "adapter board": 25, "WiFi board": 95, "jumper wires": 95,
            "USB plug": 95, "cable loops": 0}
    items = [(cover.translate([0, 0, 215]), WHITE, 1), (base, BASE, 1)]
    items += [(g.translate([0, 0, lift[k]]), COLS[k], 1) for k, g in ghosts.items()]
    draw(ax, items, 14, -70, "Exploded view: cover (top), parts, base (bottom)", zoom=0.9)
    fig.tight_layout()
    fig.savefig(out / "exploded.png")
    plt.close(fig)

    # ---- sections
    fig, axs = plt.subplots(1, 2, figsize=(15, 8), dpi=100)
    cuts = (("x", 5.0, "Side cut, 5 mm right of the middle (wall on the right)", "y (mm, toward the wall)"),
            ("y", -10.0, "Front cut through the dust sensor (inlet chamber | divider | outlet chamber)", "x (mm)"))
    col = {"cover": "#c9c9c4", "base": "#9fb3cf"}
    for ax, (axis, at, title, xlabel) in zip(axs, cuts):
        layers = [(cover, col["cover"]), (base, col["base"])]
        layers += [(g, matplotlib.colors.to_hex(COLS[k])) for k, g in ghosts.items()]
        for m, c in layers:
            if axis == "x":  # rotate so x becomes z: section coords are (-z, y)
                polys = m.rotate([0, -90, 0]).slice(at).to_polygons()
                pts = [np.column_stack([np.asarray(q)[:, 1], -np.asarray(q)[:, 0]]) for q in polys]
            else:  # rotate so y becomes z: section coords are (x, -z)
                polys = m.rotate([90, 0, 0]).slice(at).to_polygons()
                pts = [np.column_stack([np.asarray(q)[:, 0], -np.asarray(q)[:, 1]]) for q in polys]
            for q in pts:
                ax.fill(q[:, 0], q[:, 1], color=c, alpha=0.95, lw=0)
        ax.set_aspect("equal")
        ax.set_title(title)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("height (mm)")
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "sections.png")
    plt.close(fig)

    # ---- assembly steps
    g = ghosts
    fig = plt.figure(figsize=(16, 5.2), dpi=100)
    lim = ((-45, -45, -5), (45, 45, 120))
    def item(name, lift=0.0):
        return (g[name].translate([0, 0, lift]), COLS[name], 1)

    steps = [
        ("1  Sensor in, cable up", [(base, BASE, 1), item("dust sensor", 25)]),
        ("2  Adapter in its bin;\nWiFi board down the rails",
         [(base, BASE, 1), item("dust sensor"), item("adapter board"), item("WiFi board", 25), item("USB plug", 25)]),
        ("3  Cable 3 times round\nthe post, out the notch",
         [(base, BASE, 1), item("dust sensor"), item("adapter board"), item("WiFi board"), item("USB plug"),
          item("cable loops")]),
    ]
    for i, (title, items) in enumerate(steps):
        back = i == 2
        draw(fig.add_subplot(1, 4, i + 1, projection="3d"), items, 62 if back else 32, 120 if back else -60,
             title + ("\n(seen from the back)" if back else ""), lim)
    turned = base.rotate([0, 0, -25.0]).translate([0, 0, -30])
    draw(fig.add_subplot(1, 4, 4, projection="3d"), [(cover, WHITE, 1), (turned, BASE, 1)], 10, -100,
          "4  Push up into the cover,\nturn right until it clicks")
    fig.tight_layout()
    fig.savefig(out / "steps.png")
    plt.close(fig)
