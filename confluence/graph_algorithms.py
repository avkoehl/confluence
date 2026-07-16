import networkx as nx
import geopandas as gpd

from ._graph import get_or_build_graph


# -- public attribute functions ---------------------------------------------


def add_length_attribute(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    gdf = gdf.copy()
    gdf["length"] = gdf.geometry.length
    return gdf


def add_topology_attributes(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add graph-derived attributes in a single pass.

    Adds: strahler, max_upstream_length, downstream_length, outlet_id,
    mainstem, network_id, path_id, is_inlet, is_outlet.

    Length conventions:
        - max_upstream_length: longest path from any inlet to this reach's
          downstream end, *including* this reach's own length.
        - downstream_length: distance from this reach's downstream end to
          its outlet (0 for outlet reaches).

    network_id numbers disconnected components (largest by total reach
    length = 1). path_id resets per network (1 = longest inlet->outlet
    path within that network).
    """
    gdf = gdf.copy()
    LG = get_or_build_graph(gdf)

    topo_order = list(nx.topological_sort(LG))

    strahler = _compute_strahler(LG, topo_order)
    max_up = _compute_max_upstream_length(LG, topo_order)
    down_len = _compute_downstream_length(LG, topo_order)
    outlet_id = _compute_outlet_id(LG, topo_order)
    mainstem = _compute_mainstem(LG, strahler, max_up)
    network_id, path_id = _compute_network_and_path_ids(LG)

    inlets = {n for n in LG.nodes if LG.in_degree(n) == 0}
    outlets = {n for n in LG.nodes if LG.out_degree(n) == 0}

    gdf["strahler"] = gdf["stream_id"].map(strahler)
    gdf["max_upstream_length"] = gdf["stream_id"].map(max_up)
    gdf["downstream_length"] = gdf["stream_id"].map(down_len)
    gdf["outlet_id"] = gdf["stream_id"].map(outlet_id)
    gdf["mainstem"] = gdf["stream_id"].map(mainstem)
    gdf["network_id"] = gdf["stream_id"].map(network_id)
    gdf["path_id"] = gdf["stream_id"].map(path_id)
    gdf["is_inlet"] = gdf["stream_id"].isin(inlets)
    gdf["is_outlet"] = gdf["stream_id"].isin(outlets)

    gdf.attrs["_graph"] = LG
    return gdf


def add_all_attributes(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add length and topology attributes."""
    gdf = add_length_attribute(gdf)
    gdf = add_topology_attributes(gdf)
    return gdf


# -- internal computations --------------------------------------------------


def _compute_strahler(LG, topo_order):
    strahler = {}
    for sid in topo_order:
        preds = list(LG.predecessors(sid))
        if not preds:
            strahler[sid] = 1
        else:
            orders = [strahler[p] for p in preds]
            m = max(orders)
            strahler[sid] = m + 1 if orders.count(m) > 1 else m
    return strahler


def _compute_max_upstream_length(LG, topo_order):
    lengths = {}
    for sid in topo_order:
        own = LG.nodes[sid]["length"]
        preds = list(LG.predecessors(sid))
        if not preds:
            lengths[sid] = own
        else:
            lengths[sid] = own + max(lengths[p] for p in preds)
    return lengths


def _compute_downstream_length(LG, topo_order):
    lengths = {}
    for sid in reversed(topo_order):
        succs = list(LG.successors(sid))
        if not succs:
            lengths[sid] = 0.0
        else:
            # tree assumption: one successor; min protects against bifurcations
            lengths[sid] = min(
                LG.nodes[s]["length"] + lengths[s] for s in succs
            )
    return lengths


def _compute_outlet_id(LG, topo_order):
    outlet = {}
    for sid in reversed(topo_order):
        succs = list(LG.successors(sid))
        if not succs:
            outlet[sid] = sid
        else:
            outlet[sid] = outlet[succs[0]]
    return outlet


def _compute_mainstem(LG, strahler, max_up):
    mainstem = {sid: 0 for sid in LG.nodes}
    outlets = [n for n in LG.nodes if LG.out_degree(n) == 0]
    for outlet in outlets:
        current = outlet
        while True:
            mainstem[current] = 1
            preds = list(LG.predecessors(current))
            if not preds:
                break
            max_s = max(strahler[p] for p in preds)
            candidates = [p for p in preds if strahler[p] == max_s]
            if len(candidates) == 1:
                current = candidates[0]
            else:
                max_len = max(max_up[p] for p in candidates)
                longest = [p for p in candidates if max_up[p] == max_len]
                current = longest[0]
    return mainstem


def _compute_network_and_path_ids(LG):
    """Assign network_id to each weakly-connected component (largest by
    total reach length gets id 1) and path_id per-component (greedy longest
    inlet->outlet path gets id 1 within its component)."""
    components = list(nx.weakly_connected_components(LG))
    components.sort(
        key=lambda c: sum(LG.nodes[n]["length"] for n in c),
        reverse=True,
    )

    network_id = {}
    path_id = {}

    for nid, comp in enumerate(components, start=1):
        sub = LG.subgraph(comp)
        for sid in comp:
            network_id[sid] = nid

        inlets = [n for n in comp if sub.in_degree(n) == 0]
        candidates = []
        for inlet in inlets:
            path = [inlet]
            current = inlet
            while True:
                succs = list(sub.successors(current))
                if not succs:
                    break
                current = succs[0]
                path.append(current)
            plen = sum(sub.nodes[s]["length"] for s in path)
            candidates.append((plen, path))
        candidates.sort(key=lambda x: x[0], reverse=True)

        next_id = 1
        for _, path in candidates:
            claimed = False
            for sid in path:
                if sid in path_id:
                    break
                path_id[sid] = next_id
                claimed = True
            if claimed:
                next_id += 1

    return network_id, path_id
