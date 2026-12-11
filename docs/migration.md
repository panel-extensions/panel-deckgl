# Migrating from Panel

Panel used to include the `DeckGL` pane as `pn.pane.DeckGL`. It now lives in `panel-deckgl` with the same core API plus new camera, basemap, and data backend features.

## Imports

Replace `pn.pane.DeckGL` with imports from `panel_deckgl`:

```python
from panel_deckgl import BASEMAPS, DeckGL, DeckGLClickEvent, DeckGLHoverEvent
```

## Extension

`pn.extension("deckgl")` is no longer required. deck.gl 9, `@loaders.gl`, and MapLibre GL 5 are compiled ahead of time into `panel-deckgl`'s ESM bundle and loaded on demand the first time a `DeckGL` pane is rendered. Declaring `pn.extension("deckgl")` still works on Panel versions that discover extensions via the `panel.extensions` entry point.

## Basemap Changes

- Any MapLibre-compatible style URL or inline MapLibre style JSON `dict` is now rendered with the bundled MapLibre GL 5 engine, not only URLs containing `"carto"`.
- Mapbox GL JS is no longer loaded unconditionally on page load. It is fetched lazily from Mapbox's CDN only when `mapStyle` starts with `mapbox://`.
- Built-in basemap presets are available via `BASEMAPS` and the `map_style` parameter (for example `DeckGL(spec, map_style="carto-positron")`).

## JavaScript Callbacks and Model Internals

The pane is now built on Panel's `JSComponent` instead of a custom Bokeh TypeScript model. Parameter values live on the Bokeh model's `data` object:

```python
# Before
widget.jslink(deck_pane, code={"value": "target.tooltip = source.value"})

# After
widget.jslink(deck_pane, code={"value": "target.data.tooltips = source.value"})
```

`jslink` with a parameter mapping such as `widget.jslink(deck_pane, value="tooltips")` and `deck_pane.controls(jslink=True)` work unchanged.

Code that inspected internal Bokeh model attributes directly should note that:

- The top-level spec lives at `model.data._spec` instead of `model.data`.
- Layer specifications live at `model.data._layers` instead of `model.layers`.
- The initial view state lives at `model.data._initial_view_state` instead of `model.initialViewState`.
- Layer `ColumnDataSource` instances live at `model.data._data_sources` instead of `model.data_sources`.
- Synced parameters (`tooltips`, `mapbox_api_key`, `configuration`, `click_state`, `hover_state`, `view_state`, `throttle`, `interleaved`) live on `model.data.<param>` using their Python parameter names.
- Global `window.deck` and `window.maplibregl` symbols are no longer injected on `window` because they are bundled as ES modules.

## New Capabilities

- **Programmatic camera control**: `fly_to()`, `fit_bounds()`, and writable `view_state`.
- **Event callbacks**: `on_click()` and `on_hover()` delivering `DeckGLClickEvent` and `DeckGLHoverEvent` objects with the picked datum (`event.object`).
- **Interleaved basemap layers**: `interleaved=True` uses `@deck.gl/mapbox`'s `MapboxOverlay` so deck.gl layers share the MapLibre WebGL context and support `beforeId`.
- **Modern data backends**: Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__`, binary NumPy attribute buffers, and incremental `stream()` / `patch()`.
