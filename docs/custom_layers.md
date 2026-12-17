# Custom layers

`DeckGL` resolves `@@type` names against the layers, views and extensions that ship with deck.gl. Other packages can add their own deck.gl layer classes by registering a layer module, and those layers can exchange messages, including large binary payloads, with Python over a per-layer channel.

## Writing a layer module

A layer module is an ES module whose default export is a function. `DeckGL` calls it once per page with the deck.gl modules compiled into its own bundle, keyed by package name, and merges the returned [JSONConverter configuration](https://deck.gl/docs/api-reference/json/conversion-reference) into the converter:

```javascript
// my_layers.js
export default function (imports) {
  const {CompositeLayer} = imports["@deck.gl/core"]
  const {ScatterplotLayer} = imports["@deck.gl/layers"]

  class HaloLayer extends CompositeLayer {
    renderLayers() {
      return new ScatterplotLayer(this.getSubLayerProps({
        id: "halo",
        data: this.props.data,
        getPosition: this.props.getPosition,
        getFillColor: [255, 140, 0, 80],
        getRadius: 3000,
      }))
    }
  }
  HaloLayer.layerName = "HaloLayer"

  return {classes: {HaloLayer}}
}
```

The function receives `@deck.gl/core`, `@deck.gl/layers`, `@deck.gl/aggregation-layers`, `@deck.gl/geo-layers`, `@deck.gl/mesh-layers`, `@deck.gl/extensions`, `@deck.gl/carto`, `@luma.gl/core`, `@luma.gl/engine` and `@loaders.gl/core`. It may return a Promise, e.g. to initialize WebAssembly first, and may return `{classes, functions, enumerations, constants}` or just a mapping of class names to classes. A default export that is a plain object is used as the configuration directly.

Layer classes must extend the classes passed in rather than ones imported from npm. deck.gl checks layers with `instanceof`, so a module that bundles its own copy of `@deck.gl/core` defines layers the pane cannot render, and bare `@deck.gl/*` imports do not resolve in every context `DeckGL` renders in. The module should therefore not import `@deck.gl/*`, `@luma.gl/*` or `@loaders.gl/*` at runtime; TypeScript `import type` statements are fine because they are erased. Other dependencies can be bundled into the module.

## Registering a module

Register the module once, typically when your package is imported:

```python
from pathlib import Path

from panel_deckgl import DeckGL

DeckGL.register_layer_module("my-layers", Path(__file__).parent / "my_layers.js", layers=["HaloLayer"])
```

Once registered, the layer can be used like a built-in one, from a JSON spec or `pydeck.Layer("HaloLayer", ...)`:

```python
DeckGL({
    "initialViewState": {"longitude": 6.2, "latitude": 46.2, "zoom": 9},
    "layers": [{"@@type": "HaloLayer", "data": df, "getPosition": "@@=[lng, lat]"}],
})
```

`layers` lists the `@@type` names the module provides, so only panes that use one of them load it. Without it every pane loads the module. A single pane can also load extra modules through the `layer_modules` parameter, which maps names to URLs or paths and overrides registered modules of the same name:

```python
DeckGL(spec, layer_modules={"my-layers": "https://cdn.example.com/my-layers@1.0/index.js"})
```

Modules are loaded with a dynamic `import()` before the specification is first converted. When the set of modules changes, for example because a layer type from a registered module is added to the specification, the new modules are loaded and the specification is converted again. The deck itself is not rebuilt, so the camera, the basemap and the state of existing layers are kept.

### How modules reach the browser

A module can be a URL or a local file. URLs are imported as they are, so they need network access. Local files work offline:

- If the file lives in a directory registered as a Bokeh extension, `panel serve` loads it from that directory by URL. Relative imports and `import.meta.url` work, and the browser caches the file.
- Jupyter loads it by URL from Panel's Jupyter server extension only if the server process can find the directory too. The server doesn't see `extension_dirs` registered in the kernel, so it only resolves the conventional layout: an extension named `my-package` whose directory is the `dist` folder of the importable package `my_package`.
- Otherwise, and always in `save(..., resources="inline")` exports, the source is inlined into the page and imported from a `blob:` URL. The module then has to be a single file.

To serve a package's modules by URL, register its `dist` directory with Bokeh under the package's name:

```python
from bokeh.embed.bundle import extension_dirs

extension_dirs["my-package"] = Path(__file__).parent / "dist"
```

Only files inside a registered directory are ever served; other files are only inlined.

## Messaging between layers and Python

Every layer can open a channel to Python keyed by its layer id. The channel is available on the layer context as `this.context.userData.panelChannel(layerId)`:

```javascript
class TileRequestLayer extends CompositeLayer {
  initializeState() {
    const channel = this.context.userData.panelChannel(this.id)
    const unsubscribe = channel.onMessage((msg, buffers) => {
      // buffers is a list of ArrayBuffers
      this.setState({image: new Uint8ClampedArray(buffers[0]), meta: msg})
    })
    this.setState({channel, unsubscribe})
    channel.send({kind: "request", viewport: this.context.viewport.getBounds()})
  }

  finalizeState(context) {
    this.state.unsubscribe()
    super.finalizeState(context)
  }
}
```

`send(msg, buffers)` takes a JSON serializable message and an optional list of `ArrayBuffer`s or typed arrays. On the Python side, register a handler for the layer id with `on_layer_msg`. It receives a `DeckGLLayerMessage` with the `layer` id, the `msg` and the `buffers` as `memoryview`s, and may be async:

```python
import numpy as np

async def on_request(message):
    image = await render_tile(message.msg["viewport"])  # e.g. a (h, w, 4) uint8 array
    message.reply({"width": image.shape[1], "height": image.shape[0]}, [image])

pane.on_layer_msg("tiles", on_request)
```

`message.reply()` answers the view the message came from and can be called at any time, including after the handler returned or from another thread. `pane.send_layer_msg(layer_id, msg, buffers)` sends to the layer in every view of the pane. Buffers may be `bytes`, `bytearray`, `memoryview`s or NumPy arrays, which arrive in the browser as `ArrayBuffer`s with the raw bytes of the array. Use `remove_layer_msg_callback(layer_id, callback)` to remove a handler.

Messages are carried by Panel's component message transport, which Bokeh sends as binary websocket frames (or binary comm buffers in Jupyter), so buffers are never base64 or JSON encoded. A few caveats:

- Messages for a layer id without a listener are dropped, e.g. while the deck is being rebuilt. Layers should send a request from `initializeState` rather than rely on Python pushing data before they exist.
- The Bokeh server rejects websocket messages from the browser larger than 20 MB by default. Raise the limit with `panel serve --websocket-max-message-size` or `pn.serve(..., websocket_max_message_size=...)` if layers send more. Messages from Python to the browser are not limited.
- In exports saved with `save()` there is no Python process, so channel messages go nowhere.
