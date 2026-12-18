# Releases

## 0.1.0 (2026-12-18)

First release of the `DeckGL` pane as a standalone package, ported from Panel core's `pn.pane.DeckGL`. Requires Panel 1.11 or newer and Python 3.12 or newer.

- Reimplemented the frontend as a compiled Panel `JSComponent` ESM bundle with deck.gl 9.4.2, `@loaders.gl` 4.5.5, and MapLibre GL 5.24.1.
- The bundle is served by `panel serve` and Panel's Jupyter server extension, inlined with `pn.extension(inline=True)` and `save(..., resources="inline")`, and otherwise loaded from `cdn.holoviz.org`, so notebook output and `save(..., resources="cdn")` files no longer embed several megabytes of JavaScript.
- Added curated `BASEMAPS` presets, `map_style` parameter, inline MapLibre style dicts, and `interleaved=True` `MapboxOverlay` mode.
- Added `fly_to()`, `fit_bounds()`, writable `view_state`, and `on_click()` / `on_hover()` callbacks with picked object payloads.
- Added support for Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__`, binary NumPy layer attributes, and incremental `stream()` / `patch()`.
- Added `DeckGL.register_layer_module()` and the `layer_modules` parameter to load ES modules that provide extra deck.gl layer classes. Module factories receive the bundle's own deck.gl, luma.gl and loaders.gl modules, and local module files work offline in `panel serve`, Jupyter and inline saves.
- Added a per-layer message channel: layers call `context.userData.panelChannel(layerId)` to `send()` messages with binary buffers to Python handlers registered with `DeckGL.on_layer_msg()`, which can reply with `DeckGLLayerMessage.reply()`. `DeckGL.send_layer_msg()` pushes messages to a layer. Buffers are sent as binary frames without base64 encoding.
