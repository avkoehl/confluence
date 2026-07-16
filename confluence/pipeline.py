import geopandas as gpd

from .graph_algorithms import add_all_attributes


def analyze_network(vector_network: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Annotate a vector stream network with length and topology attributes
    (strahler, mainstem, network/path IDs, upstream/downstream lengths). See
    add_all_attributes and add_topology_attributes for details on individual
    columns.
    """
    return add_all_attributes(vector_network)
