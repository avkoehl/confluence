# confluence

Given a vector stream network, compute topology and derived attributes:
Strahler order, mainstem, network and path IDs, upstream/downstream queries,
and cross sections. 

```python
from confluence import analyze_network

annotated = analyze_network(vector_network)
```

![Derived network attributes: Strahler order with inlets/outlets, mainstem, path id, and reach/upstream/downstream lengths](assets/confluence.png)

<sub>Only the largest connected network (by network_id) is shown.</sub>

```python
from confluence import create_cross_sections

cross_sections = create_cross_sections(
    annotated.geometry, interval_distance=200, width=500
)
```

![Cross-section lines generated at regular intervals along the stream network](assets/confluence_cross_sections.png)

<sub>Regenerate: `uv run --group example python examples/plot.py`</sub>
