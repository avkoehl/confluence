import networkx as nx
import geopandas as gpd

from ._graph import build_line_graph


def vector_to_graph(lines: gpd.GeoDataFrame) -> nx.DiGraph:
    """Convert a GeoDataFrame of stream reaches to a line graph.

    Nodes are reaches keyed by stream_id; edges represent flow from one
    reach into the next. Each node carries 'geometry' and 'length'.
    """
    return build_line_graph(lines)


def graph_to_vector(G: nx.DiGraph) -> gpd.GeoDataFrame:
    """Convert a line graph back to a GeoDataFrame.

    Stream_id is taken from node keys; all node attributes become columns.
    """
    rows = []
    for sid, data in G.nodes(data=True):
        row = {"stream_id": sid}
        row.update(data)
        rows.append(row)
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs=G.graph.get("crs"))
    return gdf
