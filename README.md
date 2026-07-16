# confluence

Given a vector stream network (e.g. from `catchment.streams_to_vector`),
compute topology and derived attributes: Strahler order, mainstem, network
and path IDs, upstream/downstream queries, and cross sections. Pure
vector/graph operations — no raster inputs.

```python
from confluence import analyze_network

annotated = analyze_network(vector_network)
```
