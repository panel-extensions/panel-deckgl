# panel-deckgl

Interactive [deck.gl](https://deck.gl/) and [PyDeck](https://deckgl.readthedocs.io/) geospatial visualization pane for [Panel](https://panel.holoviz.org/), built on deck.gl 9 and MapLibre GL 5.

`panel-deckgl` provides a standalone `DeckGL` pane for Python 3.12+ and Panel 1.11+.

![DeckGL example](docs/assets/DeckGL.webp)

## Features

- Render deck.gl JSON specifications and `pydeck.Deck` objects with deck.gl 9 and `@loaders.gl`
- Bundled MapLibre GL 5 with `BASEMAPS` presets (`carto-positron`, `carto-dark-matter`, `carto-voyager`, `openfreemap-liberty`, `osm`, `blank`, and more), any MapLibre style URL, or inline style JSON dicts
- Optional `interleaved=True` rendering via `@deck.gl/mapbox` `MapboxOverlay`, sharing MapLibre's WebGL context so deck.gl layers can interleave with basemap labels using `beforeId`
- Lazy Mapbox GL JS loading when a `mapbox://` style is used with `mapbox_api_key`
- Programmatic camera control with `fly_to()`, `fit_bounds()`, and writable `view_state`
- Interaction callbacks via `on_click()` and `on_hover()` delivering `DeckGLClickEvent` and `DeckGLHoverEvent` objects with the picked datum
- Modern data backends: pandas DataFrames, Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__` objects, and binary NumPy attribute buffers
- Efficient incremental updates via `stream()` and `patch()` backed by Bokeh `ColumnDataSource`
- Ahead-of-time compiled ESM bundle that works offline in `panel serve`, Jupyter with Panel's server extension or `pn.extension(inline=True)`, and `save(..., resources="inline")` exports, and loads from `cdn.holoviz.org` everywhere else (see [Loading the bundle](#loading-the-bundle))
- Custom deck.gl layer classes shipped by other packages via `DeckGL.register_layer_module()`, with a per-layer binary message channel to Python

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

For large point clouds, pass NumPy arrays directly as binary attributes:

```python
import numpy as np

rng = np.random.default_rng(42)
n = 50_000
lngs = rng.normal(-122.2, 0.15, n)
lats = rng.normal(37.65, 0.12, n)
colors = rng.integers(80, 255, (n, 4), dtype=np.uint8)
binary_layer = {
    "@@type": "ScatterplotLayer",
    "id": "cloud",
    "data": {
        "length": n,
        "attributes": {
            "getPosition": {"value": np.column_stack([lngs, lats]).astype(np.float32), "size": 2},
            "getFillColor": {"value": colors, "size": 4},
        },
    },
    "getRadius": 100,
}
```

## Custom Layers

Packages can add their own deck.gl layers. A layer module's default export is a function that receives the bundle's deck.gl modules, so custom layers extend the same classes the pane renders with:

```javascript
// my_layers.js
export default function (imports) {
  const {CompositeLayer} = imports["@deck.gl/core"]
  const {ScatterplotLayer} = imports["@deck.gl/layers"]

  class HaloLayer extends CompositeLayer {
    renderLayers() {
      return new ScatterplotLayer(this.getSubLayerProps({id: "halo", data: this.props.data, getPosition: this.props.getPosition}))
    }
  }
  HaloLayer.layerName = "HaloLayer"
  return {classes: {HaloLayer}}
}
```

```python
from pathlib import Path

DeckGL.register_layer_module("my-layers", Path(__file__).parent / "my_layers.js", layers=["HaloLayer"])

pane = DeckGL({"layers": [{"@@type": "HaloLayer", "id": "halo", "data": df, "getPosition": "@@=[lng, lat]"}]})
```

Layers can talk to Python over a channel keyed by layer id. In the layer, `this.context.userData.panelChannel(this.id)` returns a channel with `send(msg, buffers)` and `onMessage((msg, buffers) => ...)`, and in Python:

```python
async def on_message(message):
    image = await render(message.msg)
    message.reply({"shape": image.shape}, [image])  # arrives as an ArrayBuffer

pane.on_layer_msg("halo", on_message)
```

Buffers travel as binary websocket frames or comm buffers, never base64 encoded. See [Custom layers](docs/custom_layers.md) for the module contract, how modules are served offline and the messaging API.

## Development

`panel-deckgl` uses [pixi](https://pixi.sh) to manage development, compilation, testing, and documentation environments:

```bash
pixi run postinstall    # Install the package and its Panel entry point
pixi run compile        # Build the ESM bundle and static CSS assets
pixi run test           # Run unit tests
pixi run test-ui        # Run Playwright UI tests
pixi run pre-commit-run # Run linters and formatters
```

See the [migration guide](docs/migration.md) if you are moving from `pn.pane.DeckGL`.
