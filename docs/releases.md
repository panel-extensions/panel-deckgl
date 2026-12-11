# Releases

## 0.1.0

- Initial standalone release ported from Panel core's `pn.pane.DeckGL`.
- Reimplemented frontend as a compiled Panel `JSComponent` ESM bundle with deck.gl 9.4.2, `@loaders.gl` 4.5.5, and MapLibre GL 5.24.1.
- Added curated `BASEMAPS` presets, `map_style` parameter, inline MapLibre style dicts, and `interleaved=True` `MapboxOverlay` mode.
- Added `fly_to()`, `fit_bounds()`, writable `view_state`, and `on_click()` / `on_hover()` callbacks with picked object payloads.
- Added support for Polars DataFrames, PyArrow Tables, GeoPandas `GeoDataFrame` / `__geo_interface__`, binary NumPy layer attributes, and incremental `stream()` / `patch()`.
