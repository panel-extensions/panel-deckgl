# Migrating from Panel

Panel 1.11 and 1.12 include `pn.pane.DeckGL`. To use the standalone pane on these versions, construct it explicitly. `pn.panel(deck)` may still select the built-in pane.

## Imports

Replace `pn.pane.DeckGL` with imports from `panel_deckgl`:

```python
from panel_deckgl import BASEMAPS, DeckGL, DeckGLClickEvent, DeckGLHoverEvent
```

## Extension

`pn.extension("deckgl")` is no longer required. deck.gl 9, `@loaders.gl`, and MapLibre GL 5 are compiled ahead of time into `panel-deckgl`'s ESM bundle and loaded on demand the first time a `DeckGL` pane is rendered. Declaring `pn.extension("deckgl")` still works on Panel versions that discover extensions via the `panel.extensions` entry point.

## PyDeck and pick events

With `tooltips=True` (the default), a PyDeck object supplies its own tooltip. Use `tooltips=False` to turn it off or pass a dictionary to override it, for example `tooltips={"cities": {"text": "{city}"}}` for a layer with id `cities`. Templates can repeat a field or refer to a nested field such as `{properties.city}`.

`click_state` and `hover_state` still contain `coordinate`, `lngLat` and `index`, plus `layer` when a layer was picked. Set `pickable=True` on the layer to identify the row. The picked object is available to `on_click` and `on_hover` callbacks as `event.object`.

## Basemap Changes

- Any MapLibre-compatible style URL or inline MapLibre style JSON `dict` is now rendered with the bundled MapLibre GL 5 engine, not only URLs containing `"carto"`.
- An explicit `mapbox_api_key` on the pane overrides the PyDeck key, even after a style change. Set it to `None` to use the deck's key or `""` to ignore it.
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
- The ES module does not install `deck`, `maplibregl`, `loaders`, `h3` or `CartoLibrary` on `window`. Use [layer modules](custom_layers.md) to access the bundled libraries.

## New Capabilities

- **Programmatic camera control**: `fly_to()`, `fit_bounds()`, and writable `view_state`.
- **Event callbacks**: `on_click()` and `on_hover()` delivering `DeckGLClickEvent` and `DeckGLHoverEvent` objects with the picked datum (`event.object`).
- **Interleaved basemap layers**: `interleaved=True` uses `@deck.gl/mapbox`'s `MapboxOverlay` so deck.gl layers share the MapLibre WebGL context and support `beforeId`.
- **Modern data backends**: Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__`, binary NumPy attribute buffers, and incremental `stream()` / `patch()`.
