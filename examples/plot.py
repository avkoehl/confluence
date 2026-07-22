"""Generate the README figure for confluence.

Reads the committed vector stream network fixture (produced by catchment from a
30 m HUC12) and runs analyze_network, then draws a 2x3 facet of the attributes
the package derives: row 1 is topology (Strahler order with inlet/outlet markers,
mainstem, path id), row 2 is longitudinal metrics (reach length, max upstream
length, downstream length). A second figure calls create_cross_sections on the
same network and plots the generated cross-section lines.

Fixture provenance:
    catchment.extract_catchment(dem, flowlines=flowlines).vector_network
    for HUC 180101080409 (30 m, medium NHD). The raw extraction has a second,
    disconnected 1-reach network (a DEM-routing artifact); this script keeps
    only the largest network_id after calling analyze_network.

Run:
    uv run --group example python examples/plot.py
"""

from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import geopandas as gpd
from matplotlib.cm import ScalarMappable
from matplotlib.colors import BoundaryNorm, ListedColormap

from confluence import analyze_network, create_cross_sections

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ASSETS = HERE.parent / "assets"

XS_INTERVAL_DISTANCE = 200  # metres between cross-sections along each reach
XS_WIDTH = 500  # metres, full width of each cross-section


def exterior_points(net: gpd.GeoDataFrame, mask) -> tuple[list, list]:
    """Head/outlet points for the reaches in `mask`: the endpoint of each
    selected reach that no other reach shares (a degree-1 network node)."""
    counts: Counter = Counter()
    for geom in net.geometry:
        c = list(geom.coords)
        counts[(round(c[0][0]), round(c[0][1]))] += 1
        counts[(round(c[-1][0]), round(c[-1][1]))] += 1
    xs, ys = [], []
    for geom in net[mask].geometry:
        c = list(geom.coords)
        for pt in (c[0], c[-1]):
            if counts[(round(pt[0]), round(pt[1]))] == 1:
                xs.append(pt[0])
                ys.append(pt[1])
    return xs, ys


def base_style(ax) -> None:
    ax.set_axis_off()
    ax.set_aspect("equal")


def panel_strahler(ax, a) -> None:
    orders = sorted(int(o) for o in a["strahler"].dropna().unique())
    omin, omax = orders[0], orders[-1]
    base = plt.get_cmap("YlGnBu")
    n = omax - omin + 1
    cmap = ListedColormap([base(0.35 + 0.65 * i / max(n - 1, 1)) for i in range(n)])
    norm = BoundaryNorm([o - 0.5 for o in range(omin, omax + 2)], cmap.N)
    for order, grp in a.groupby("strahler"):
        grp.plot(ax=ax, color=cmap(norm(order)), linewidth=0.8 + 1.2 * (order - omin))

    ix, iy = exterior_points(a, a["is_inlet"])
    ox, oy = exterior_points(a, a["is_outlet"])
    ax.scatter(
        ix,
        iy,
        s=22,
        c="white",
        edgecolors="#333",
        linewidths=0.8,
        zorder=5,
        label="inlet",
    )
    ax.scatter(
        ox,
        oy,
        s=150,
        marker="*",
        c="#d62728",
        edgecolors="white",
        linewidths=0.6,
        zorder=6,
        label="outlet",
    )
    ax.legend(loc="lower left", fontsize=8, frameon=False)

    sm = ScalarMappable(norm=norm, cmap=cmap)
    cbar = ax.figure.colorbar(
        sm, ax=ax, shrink=0.55, pad=0.01, ticks=list(range(omin, omax + 1))
    )
    cbar.set_label("Strahler order", fontsize=8)
    ax.set_title("Strahler order  (+ inlets/outlets)", fontsize=11)


def panel_mainstem(ax, a) -> None:
    a[a["mainstem"] == 0].plot(ax=ax, color="#c7ccd1", linewidth=0.9)
    a[a["mainstem"] == 1].plot(ax=ax, color="#1f6feb", linewidth=2.4)
    ax.set_title("mainstem", fontsize=11)


def panel_path(ax, a) -> None:
    cmap = plt.get_cmap("tab20")
    ids = sorted(a["path_id"].dropna().unique())
    for i, pid in enumerate(ids):
        a[a["path_id"] == pid].plot(ax=ax, color=cmap(i % 20), linewidth=1.8)
    ax.set_title(f"path_id  ({len(ids)} paths)", fontsize=11)


def panel_continuous(ax, a, column, cmap, label) -> None:
    a.plot(
        ax=ax,
        column=column,
        cmap=cmap,
        linewidth=1.8,
        legend=True,
        legend_kwds={"shrink": 0.55, "pad": 0.01, "label": label},
    )
    ax.set_title(column, fontsize=11)


def plot_cross_sections(a: gpd.GeoDataFrame) -> None:
    xs = create_cross_sections(
        a.geometry,
        interval_distance=XS_INTERVAL_DISTANCE,
        width=XS_WIDTH,
        linestring_ids=a["stream_id"],
    )

    fig, ax = plt.subplots(figsize=(7, 6))
    a.plot(ax=ax, color="#1f6feb", linewidth=1.4, zorder=2)
    xs.plot(ax=ax, color="#d62728", linewidth=0.7, alpha=0.8, zorder=1)
    base_style(ax)
    ax.set_title(
        f"create_cross_sections  ·  every {XS_INTERVAL_DISTANCE} m, {XS_WIDTH} m wide",
        fontsize=12,
    )

    ASSETS.mkdir(exist_ok=True)
    out = ASSETS / "confluence_cross_sections.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    print(f"wrote {out}")


def main() -> None:
    network = gpd.read_file(DATA / "network.gpkg")
    a = analyze_network(network)
    largest = a["network_id"].value_counts().idxmax()
    a = a[a["network_id"] == largest]

    fig, axes = plt.subplots(2, 3, figsize=(15, 9))

    panel_strahler(axes[0, 0], a)
    panel_mainstem(axes[0, 1], a)
    panel_path(axes[0, 2], a)
    panel_continuous(axes[1, 0], a, "length", "viridis", "m")
    panel_continuous(axes[1, 1], a, "max_upstream_length", "magma", "m")
    panel_continuous(axes[1, 2], a, "downstream_length", "magma", "m")

    for ax in axes.flat:
        base_style(ax)

    fig.suptitle(
        "analyze_network  ·  topology + derived attributes", fontsize=13, y=0.98
    )
    fig.tight_layout()

    ASSETS.mkdir(exist_ok=True)
    out = ASSETS / "confluence.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    print(f"wrote {out}")

    plot_cross_sections(a)


if __name__ == "__main__":
    main()
