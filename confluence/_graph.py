import networkx as nx
import geopandas as gpd


def build_line_graph(gdf: gpd.GeoDataFrame) -> nx.DiGraph:
    """Build a line graph where nodes are reaches (keyed by stream_id) and
    edges connect a reach to the reach it flows into. Assumes geometry coords
    are ordered upstream -> downstream."""
    if "stream_id" not in gdf.columns:
        raise ValueError("gdf must have a 'stream_id' column")

    precision = 6 if gdf.crs is not None and gdf.crs.is_geographic else 2

    LG = nx.DiGraph()
    LG.graph["crs"] = gdf.crs

    starts_at = {}
    sid_down = {}

    for _, row in gdf.iterrows():
        sid = row["stream_id"]
        coords = list(row.geometry.coords)
        up = (round(coords[0][0], precision), round(coords[0][1], precision))
        down = (round(coords[-1][0], precision), round(coords[-1][1], precision))

        LG.add_node(sid, geometry=row.geometry, length=row.geometry.length)
        starts_at.setdefault(up, []).append(sid)
        sid_down[sid] = down

    for sid, down in sid_down.items():
        for next_sid in starts_at.get(down, []):
            if next_sid != sid:
                LG.add_edge(sid, next_sid)

    return LG


def get_or_build_graph(gdf: gpd.GeoDataFrame) -> nx.DiGraph:
    """Return cached graph from gdf.attrs if valid, otherwise build and cache."""
    cached = gdf.attrs.get("_graph")
    if cached is not None and set(cached.nodes) == set(gdf["stream_id"]):
        return cached
    LG = build_line_graph(gdf)
    gdf.attrs["_graph"] = LG
    return LG
