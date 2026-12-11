# panel-deckgl

Interactive [deck.gl](https://deck.gl/) and [PyDeck](https://deckgl.readthedocs.io/) geospatial visualization pane for [Panel](https://panel.holoviz.org/), built on deck.gl 9 and MapLibre GL 5.

`panel-deckgl` is the standalone home of the `DeckGL` pane that used to ship with Panel core.

![DeckGL example](docs/assets/DeckGL.webp)

## Features

- Render deck.gl JSON specifications and `pydeck.Deck` objects with deck.gl 9 and `@loaders.gl`
- Bundled offline MapLibre GL 5 basemaps with curated `BASEMAPS` presets (`carto-positron`, `carto-dark-matter`, `carto-voyager`, `openfreemap-liberty`, `osm`, `blank`, and more), any MapLibre style URL, or inline style JSON dicts
- Optional `interleaved=True` rendering via `@deck.gl/mapbox` `MapboxOverlay`, sharing MapLibre's WebGL context so deck.gl layers can interleave with basemap labels using `beforeId`
- Lazy Mapbox GL JS loading when a `mapbox://` style is used with `mapbox_api_key`
- Programmatic camera control with `fly_to()`, `fit_bounds()`, and writable `view_state`
- Interaction callbacks via `on_click()` and `on_hover()` delivering `DeckGLClickEvent` and `DeckGLHoverEvent` objects with the picked datum
- Modern data backends: pandas DataFrames, Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__` objects, and zero-copy binary/columnar NumPy attribute buffers
- Efficient incremental updates via `stream()` and `patch()` backed by Bokeh `ColumnDataSource`
- Ahead-of-time compiled ESM bundle that works offline in `panel serve`, Jupyter notebooks, and `save(..., resources="inline")` exports

## Installation

```bash
pip install panel-deckgl
```

Optional extras:

```bash
pip install "panel-deckgl[pydeck]"
pip install "panel-deckgl[geopandas]"
```

## Quick Start

```python
import pandas as pd
import panel as pn

from panel_deckgl import DeckGL

pn.extension()

df = pd.DataFrame({
    "lng": [-122.4194, -122.2711, -121.8863],
    "lat": [37.7749, 37.8044, 37.3382],
    "city": ["San Francisco", "Oakland", "San Jose"],
    "radius": [4000, 3000, 3500],
})

spec = {
    "initialViewState": {"longitude": -122.2, "latitude": 37.6, "zoom": 8.5},
    "layers": [
        {
            "@@type": "ScatterplotLayer",
            "id": "cities",
            "data": df,
            "getPosition": "@@=[lng, lat]",
            "getRadius": "@@=radius",
            "getFillColor": [255, 100, 60, 200],
            "pickable": True,
        }
    ],
}

pane = DeckGL(
    spec,
    map_style="carto-dark-matter",
    tooltips={"text": "{city}"},
    height=500,
    sizing_mode="stretch_width",
)
pane.servable()
```

Run with `panel serve app.py` or display directly in a Jupyter notebook.

## Camera Control & Interaction

```python
pane.on_click(lambda event: print(event.layer, event.index, event.object))

pane.fly_to(-122.4194, 37.7749, zoom=12, pitch=45, duration=1000)
pane.fit_bounds([-122.5, 37.3, -121.8, 37.9], padding=40)
pane.view_state = {"longitude": -122.4194, "latitude": 37.7749, "zoom": 10}
```

## Streaming, Patching, and Binary Attributes

```python
# Incrementally append or patch rows in a layer by index or layer id
pane.stream({"lng": [-122.14], "lat": [37.44], "city": ["Palo Alto"], "radius": [2500]}, layer="cities")
pane.patch({"radius": [(0, 6000)]}, layer="cities")
```

For large point clouds, pass NumPy TypedArrays directly as binary attributes:

```python
import numpy as np

n = 50_000
binary_layer = {
    "@@type": "ScatterplotLayer",
    "id": "cloud",
    "data": {
        "length": n,
        "attributes": {
            "getPosition": {"value": np.column_stack([lngs, lats]).astype(np.float32), "size": 2},
            "getFillColor": {"value": colors.astype(np.uint8), "size": 4},
        },
    },
    "getRadius": 100,
}
```

## Development

`panel-deckgl` uses [pixi](https://pixi.sh) to manage development, compilation, testing, and documentation environments:

```bash
pixi run compile        # Build the ESM bundle and static CSS assets
pixi run test           # Run unit tests
pixi run test-ui        # Run Playwright UI tests
pixi run pre-commit-run # Run linters and formatters
```

See the [migration guide](docs/migration.md) if you are moving from `pn.pane.DeckGL`.
