# panel-deckgl

Interactive [deck.gl](https://deck.gl/) and [PyDeck](https://deckgl.readthedocs.io/) geospatial visualizations in [Panel](https://panel.holoviz.org/) apps and notebooks, powered by deck.gl 9 and MapLibre GL 5.

`panel-deckgl` provides a standalone `DeckGL` pane for Python 3.12+ and Panel 1.11+.

![DeckGL example](assets/DeckGL.webp)

## Features

- Render deck.gl JSON specifications and `pydeck.Deck` objects with deck.gl 9 and `@loaders.gl`
- Bundled MapLibre GL 5 with `BASEMAPS` presets (`carto-positron`, `carto-dark-matter`, `carto-voyager`, `openfreemap-liberty`, `osm`, `blank`, and more), any MapLibre style URL, or inline style JSON dicts
- Optional `interleaved=True` rendering via `@deck.gl/mapbox` `MapboxOverlay`, sharing MapLibre's WebGL context so deck.gl layers can interleave with basemap labels using `beforeId`
- Lazy Mapbox GL JS loading when a `mapbox://` style is used with `mapbox_api_key`
- Programmatic camera control with `fly_to()`, `fit_bounds()`, and writable `view_state`
- Interaction callbacks via `on_click()` and `on_hover()` delivering `DeckGLClickEvent` and `DeckGLHoverEvent` objects with the picked datum
- Modern data backends: pandas DataFrames, Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__` objects, and binary NumPy layer attribute buffers
- Efficient incremental layer updates via `stream()` and `patch()` backed by Bokeh `ColumnDataSource`
- Ahead-of-time compiled ESM bundle that works offline in `panel serve`, Jupyter with Panel's server extension or `pn.extension(inline=True)`, and `save(..., resources="inline")` exports, and loads from `cdn.holoviz.org` everywhere else (see [Loading the bundle](#loading-the-bundle))
- [Custom layers](custom_layers.md) shipped by other packages via `DeckGL.register_layer_module()`, with a per-layer binary message channel to Python

## Installation

Install from PyPI with `pip`:

```bash
pip install panel-deckgl
```

Optional extras:

```bash
pip install "panel-deckgl[pydeck]"
pip install "panel-deckgl[geopandas]"
```

## Loading the bundle

The compiled bundle contains deck.gl, loaders.gl and MapLibre GL and is several megabytes, so a page only embeds it when it has to work offline:

- `panel serve` serves it from the installed package.
- In Jupyter it is served by Panel's Jupyter server extension when that is available, and inlined with `pn.extension(inline=True)`.
- `save(..., resources="inline")` embeds it, so the file works without network access.
- Other notebook output and `save(..., resources="cdn")` files load it from `https://cdn.holoviz.org/panel-deckgl/v<version>/`.

Development builds never use the CDN. To use a mirror for releases, set `PANEL_DECKGL_CDN_ROOT` before importing `panel_deckgl`. Include the package path and trailing `v`, for example `https://mirror.example.com/panel-deckgl/v`.

The bundle includes the map renderer, not map tiles. Use `map_style="blank"` and local data for an offline example.

## Usage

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

Put the code in `app.py` and serve it with `panel serve app.py`, or run it in a notebook.

The [reference notebook](https://github.com/panel-extensions/panel-deckgl/blob/main/examples/reference/DeckGL.ipynb) shows how to move the camera, respond to clicks and stream data.
Code written against `pn.pane.DeckGL` mostly needs an import change; see [Migrating from Panel](migration.md).
