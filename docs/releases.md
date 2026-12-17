# Releases

## Unreleased

- Requires Panel 1.11 or newer and Python 3.12 or newer, since the pane uses Panel's `panel.util.dataframe` helpers.
- Added `DeckGL.register_layer_module()` and the `layer_modules` parameter to load ES modules that provide extra deck.gl layer classes. Module factories receive the bundle's own deck.gl, luma.gl and loaders.gl modules, and local module files work offline in `panel serve`, Jupyter and inline saves.
- Added a per-layer message channel: layers call `context.userData.panelChannel(layerId)` to `send()` messages with binary buffers to Python handlers registered with `DeckGL.on_layer_msg()`, which can reply with `DeckGLLayerMessage.reply()`. `DeckGL.send_layer_msg()` pushes messages to a layer. Buffers are sent as binary frames without base64 encoding.

## 0.1.0

- Initial standalone release ported from Panel core's `pn.pane.DeckGL`.
- Reimplemented frontend as a compiled Panel `JSComponent` ESM bundle with deck.gl 9.4.2, `@loaders.gl` 4.5.5, and MapLibre GL 5.24.1.
- Added curated `BASEMAPS` presets, `map_style` parameter, inline MapLibre style dicts, and `interleaved=True` `MapboxOverlay` mode.
- Added `fly_to()`, `fit_bounds()`, writable `view_state`, and `on_click()` / `on_hover()` callbacks with picked object payloads.
- Added support for Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__`, binary NumPy layer attributes, and incremental `stream()` / `patch()`.
