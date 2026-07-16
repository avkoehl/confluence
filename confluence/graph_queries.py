import networkx as nx
import geopandas as gpd

from ._graph import get_or_build_graph


def upstream_stream_ids(
    gdf: gpd.GeoDataFrame, stream_id, include_self: bool = False
) -> set:
    """All stream_ids that drain into the given reach."""
    LG = get_or_build_graph(gdf)
    ups = set(nx.ancestors(LG, stream_id))
    if include_self:
        ups.add(stream_id)
    return ups


def downstream_stream_ids(
    gdf: gpd.GeoDataFrame, stream_id, include_self: bool = False
) -> set:
    """All stream_ids downstream of the given reach, down to the outlet."""
    LG = get_or_build_graph(gdf)
    downs = set(nx.descendants(LG, stream_id))
    if include_self:
        downs.add(stream_id)
    return downs


def path_to_outlet(gdf: gpd.GeoDataFrame, stream_id) -> list:
    """Ordered list of stream_ids from the given reach down to the outlet
    (inclusive)."""
    LG = get_or_build_graph(gdf)
    path = [stream_id]
    current = stream_id
    while True:
        succs = list(LG.successors(current))
        if not succs:
            break
        current = succs[0]
        path.append(current)
    return path


def inlets_above(gdf: gpd.GeoDataFrame, stream_id) -> set:
    """Inlet reaches (no upstream neighbors) that drain into the given reach."""
    LG = get_or_build_graph(gdf)
    ancestors = nx.ancestors(LG, stream_id)
    return {s for s in ancestors if LG.in_degree(s) == 0}


def distance_to_outlet(gdf: gpd.GeoDataFrame, stream_id) -> float:
    """Distance from the given reach's downstream end to its outlet.

    Reads from the 'downstream_length' column if present; otherwise computes
    from the cached graph.
    """
    if "downstream_length" in gdf.columns:
        val = gdf.loc[gdf["stream_id"] == stream_id, "downstream_length"]
        if len(val):
            return float(val.iloc[0])
    LG = get_or_build_graph(gdf)
    d = 0.0
    current = stream_id
    while True:
        succs = list(LG.successors(current))
        if not succs:
            return d
        nxt = succs[0]
        d += LG.nodes[nxt]["length"]
        current = nxt


def distance_to_furthest_head(gdf: gpd.GeoDataFrame, stream_id) -> float:
    """Longest path length from any inlet down to this reach's downstream end,
    including this reach's own length.

    Reads from the 'max_upstream_length' column if present; otherwise
    computes from the cached graph.
    """
    if "max_upstream_length" in gdf.columns:
        val = gdf.loc[gdf["stream_id"] == stream_id, "max_upstream_length"]
        if len(val):
            return float(val.iloc[0])
    LG = get_or_build_graph(gdf)
    # walk upstream DP on the induced subgraph of ancestors + self
    subnodes = set(nx.ancestors(LG, stream_id)) | {stream_id}
    sub = LG.subgraph(subnodes)
    lengths = {}
    for sid in nx.topological_sort(sub):
        own = LG.nodes[sid]["length"]
        preds = list(sub.predecessors(sid))
        lengths[sid] = own + (max(lengths[p] for p in preds) if preds else 0.0)
    return lengths[stream_id]
