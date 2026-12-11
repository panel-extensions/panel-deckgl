import * as deckCore from "@deck.gl/core"
import * as deckLayers from "@deck.gl/layers"
import * as deckAgg from "@deck.gl/aggregation-layers"
import * as deckGeo from "@deck.gl/geo-layers"
import * as deckMesh from "@deck.gl/mesh-layers"
import * as deckExt from "@deck.gl/extensions"
import {JSONConverter} from "@deck.gl/json"
import * as carto from "@deck.gl/carto"
import {registerLoaders} from "@loaders.gl/core"
import {CSVLoader} from "@loaders.gl/csv"
import {JSONLoader} from "@loaders.gl/json"
import {Tiles3DLoader} from "@loaders.gl/3d-tiles"
import maplibregl from "maplibre-gl"
import {makeTooltip} from "./tooltips.js"

const {Deck, WebMercatorViewport, COORDINATE_SYSTEM} = deckCore

const WEBGL_UNAVAILABLE = "This browser can't draw this map: WebGL is unavailable"
const MAPBOX_GL_VERSION = "3.0.1"

registerLoaders([Tiles3DLoader, CSVLoader, JSONLoader])

// Extract standard WebGL/WebGL2 numeric constants without vendoring a giant table.
const GL = {}
if (typeof WebGL2RenderingContext !== "undefined") {
  for (const key of Object.getOwnPropertyNames(WebGL2RenderingContext)) {
    const val = WebGL2RenderingContext[key]
    if (typeof val === "number") {
      GL[key] = val
    }
  }
}

let _webgl2 = null

// deck.gl 9 and MapLibre both need WebGL2. The probe context is released
// straight away because browsers cap the number of live contexts per page.
function webgl2_available() {
  if (_webgl2 == null) {
    try {
      const gl = document.createElement("canvas").getContext("webgl2")
      _webgl2 = gl != null
      gl?.getExtension("WEBGL_lose_context")?.loseContext()
    } catch {
      _webgl2 = false
    }
  }
  return _webgl2
}

// deck.gl reports a failed device to onError and then rethrows it from a
// promise nobody awaits, which would surface as an uncaught page error.
const _reported = new WeakSet()
if (typeof window !== "undefined") {
  window.addEventListener("unhandledrejection", (event) => {
    if (event.reason instanceof Object && _reported.has(event.reason)) {
      event.preventDefault()
    }
  })
}

function debounce(fn, wait) {
  let timeout = null
  return (...args) => {
    clearTimeout(timeout)
    timeout = setTimeout(() => fn(...args), wait)
  }
}

function unavailableEl() {
  const el = document.createElement("div")
  el.className = "deckgl-unavailable"
  el.style.cssText =
    "display: flex; align-items: center; justify-content: center; text-align: center; width: 100%; height: 100%; padding: 1em; box-sizing: border-box; opacity: 0.7;"
  el.setAttribute("role", "status")
  el.textContent = WEBGL_UNAVAILABLE
  return el
}

function extractClasses() {
  const classesDict = {}
  const modules = [deckCore, deckLayers, deckAgg, deckGeo, deckMesh, deckExt]
  for (const mod of modules) {
    for (const key of Object.keys(mod)) {
      if (key.charAt(0) === key.charAt(0).toUpperCase()) {
        classesDict[key] = mod[key]
      }
    }
  }
  if (carto?.CARTO_LAYERS) {
    for (const key of Object.keys(carto.CARTO_LAYERS)) {
      if (key.endsWith("Layer")) {
        classesDict[key] = carto.CARTO_LAYERS[key]
      }
    }
  }
  return classesDict
}

function extractFunctions() {
  const functionDict = {}
  if (carto?.CARTO_SOURCES) {
    for (const key of Object.keys(carto.CARTO_SOURCES)) {
      if (key.toLowerCase().endsWith("source")) {
        functionDict[key] = carto.CARTO_SOURCES[key]
      }
    }
  }
  return functionDict
}

function createConverter() {
  return new JSONConverter({
    configuration: {
      classes: extractClasses(),
      functions: extractFunctions(),
      enumerations: {
        COORDINATE_SYSTEM,
        GL,
      },
      constants: {
        Tiles3DLoader,
        CSVLoader,
        JSONLoader,
      },
    },
  })
}

function transformCdsToRecords(cds) {
  if (!cds) {
    return []
  }
  const columns = cds.columns()
  const cdsLength = cds.get_length()
  if (columns.length === 0 || cdsLength == null) {
    return []
  }
  const accessors = []
  for (const column of columns) {
    const array = cds.get_array(column)
    const shape = array[0] == null || array[0].shape == null ? null : array[0].shape
    if (shape != null && shape.length > 1 && typeof shape[0] === "number") {
      const width = shape[1]
      accessors.push([column, (i) => array.slice(i * width, i * width + width)])
    } else if (array.length !== cdsLength && array.length % cdsLength === 0) {
      const offset = array.length / cdsLength
      accessors.push([column, (i) => array.slice(i * offset, i * offset + offset)])
    } else {
      accessors.push([column, (i) => array[i]])
    }
  }
  const records = new Array(cdsLength)
  for (let i = 0; i < cdsLength; i++) {
    const item = {}
    for (const [column, get] of accessors) {
      item[column] = get(i)
    }
    records[i] = item
  }
  return records
}

let MAPBOX_GL_PROMISE = null

function loadMapboxGL() {
  if (typeof window !== "undefined" && window.mapboxgl) {
    return Promise.resolve(window.mapboxgl)
  }
  if (MAPBOX_GL_PROMISE == null) {
    MAPBOX_GL_PROMISE = new Promise((resolve, reject) => {
      if (!document.querySelector("link[data-panel-deckgl-mapbox-css]")) {
        const link = document.createElement("link")
        link.rel = "stylesheet"
        link.dataset.panelDeckglMapboxCss = ""
        link.href = `https://api.mapbox.com/mapbox-gl-js/v${MAPBOX_GL_VERSION}/mapbox-gl.css`
        document.head.appendChild(link)
      }
      const script = document.createElement("script")
      script.src = `https://api.mapbox.com/mapbox-gl-js/v${MAPBOX_GL_VERSION}/mapbox-gl.js`
      script.async = true
      script.onload = () => resolve(window.mapboxgl)
      script.onerror = (err) => {
        MAPBOX_GL_PROMISE = null
        reject(new Error(`Failed to load Mapbox GL JS: ${err}`))
      }
      document.head.appendChild(script)
    })
  }
  return MAPBOX_GL_PROMISE
}

function isMapboxStyle(mapStyle) {
  return typeof mapStyle === "string" && mapStyle.startsWith("mapbox://")
}

function mapCamera(viewState) {
  if (viewState?.longitude == null || viewState?.latitude == null) {
    return {}
  }
  const {longitude, latitude, ...rest} = viewState
  return {center: [longitude, latitude], ...rest}
}

export function render({model, view, el}) {
  let deck = null
  let map = null
  let jsonConverter = createConverter()
  let connectedSources = []
  let destroyed = false
  let renderGeneration = 0
  let currentMapStyleKey = null
  let pendingUpdate = false
  let pendingRebuild = false
  let pendingJumpViewState = null

  const viewTimeout = model.throttle?.view || 200
  const viewCb = debounce((event) => onViewStateEvent(event), viewTimeout)

  const syncViewHandles = () => {
    if (view) {
      view.deckGL = deck
      view._map = map
    }
  }

  function onClickEvent(event) {
    const clickState = {
      coordinate: event.coordinate,
      lngLat: event.coordinate,
      index: event.index,
    }
    if (event.layer) {
      clickState.layer = event.layer.id
    }
    model.click_state = clickState
  }

  function onHoverEvent(event) {
    if (event.coordinate == null) {
      return
    }
    const hoverState = {
      coordinate: event.coordinate,
      lngLat: event.coordinate,
      index: event.index,
    }
    if (event.layer) {
      hoverState.layer = event.layer.id
    }
    model.hover_state = hoverState
  }

  function onViewStateEvent(event) {
    const vs = {...event.viewState}
    delete vs.normalize
    for (const p in vs) {
      if (p.startsWith("transition")) {
        delete vs[p]
      }
    }
    const viewport = new WebMercatorViewport(vs)
    vs.nw = viewport.unproject([0, 0])
    vs.se = viewport.unproject([viewport.width, viewport.height])
    model.view_state = vs
  }

  function jumpMap(viewState) {
    // deck.gl does not emit onViewStateChange when a new initialViewState is
    // applied, so the separate MapLibre/Mapbox basemap has to be moved explicitly.
    const camera = mapCamera(viewState)
    if (map && camera.center) {
      map.jumpTo(camera)
    }
  }

  function syncViewState(event) {
    jumpMap(event.viewState)
    viewCb(event)
  }

  function resolveLayers() {
    const sources = model._data_sources || []
    return (model._layers || []).map((layer) => {
      if (typeof layer.data === "number" && sources[layer.data]) {
        return {...layer, data: transformCdsToRecords(sources[layer.data])}
      }
      return {...layer}
    })
  }

  function getData() {
    const hoverTimeout = model.throttle?.hover || 100
    const hoverCb = debounce((event) => onHoverEvent(event), hoverTimeout)
    return {
      ...(model._spec || {}),
      layers: resolveLayers(),
      initialViewState: model._initial_view_state || {},
      onViewStateChange: (event) => syncViewState(event),
      onClick: (event) => onClickEvent(event),
      onHover: hoverCb,
    }
  }

  function dispose() {
    // finalize() leaves deck.gl's context alive until it is collected, and
    // Chrome evicts the oldest contexts past its limit.
    const gl = deck?.device?.gl
    deck?.finalize()
    gl?.getExtension("WEBGL_lose_context")?.loseContext()
    deck = null
    if (map) {
      const mapGl = map.painter?.context?.gl
      map.remove()
      mapGl?.getExtension("WEBGL_lose_context")?.loseContext()
      map = null
    }
    syncViewHandles()
  }

  function renderUnavailable() {
    dispose()
    el.replaceChildren()
    const container = document.createElement("div")
    container.className = "deckgl"
    container.style.width = "100%"
    container.style.height = "100%"
    container.appendChild(unavailableEl())
    el.appendChild(container)
  }

  function onDeckError(currentDeck, error, layer) {
    // Without a device deck.gl could not create its WebGL context, so
    // nothing will ever be drawn.
    if (layer == null && currentDeck != null && currentDeck.device == null) {
      console.warn(error)
      if (error instanceof Object) {
        _reported.add(error)
      }
      if (currentDeck === deck) {
        renderUnavailable()
      }
    } else {
      console.error(error)
    }
  }

  function buildDeck() {
    renderGeneration += 1
    const gen = renderGeneration
    dispose()
    el.replaceChildren()

    if (!webgl2_available()) {
      renderUnavailable()
      return
    }

    const container = document.createElement("div")
    container.className = "deckgl"
    container.style.position = "relative"
    container.style.width = "100%"
    container.style.height = "100%"
    el.appendChild(container)

    jsonConverter = createConverter()
    if (model.configuration) {
      try {
        const cfg = new Function(`return (${model.configuration})`)()
        jsonConverter.mergeConfiguration(cfg)
      } catch (err) {
        console.error(err)
      }
    }

    const jsonInput = getData()
    const props = jsonConverter.convert(jsonInput)
    const getTooltip = makeTooltip(model.tooltips, props.layers)
    const mapStyle = props.mapStyle
    currentMapStyleKey = JSON.stringify(mapStyle ?? null)
    delete props.mapStyle
    delete props.mapProvider

    if (mapStyle != null) {
      const mapContainer = document.createElement("div")
      mapContainer.style.position = "absolute"
      mapContainer.style.inset = "0"
      mapContainer.style.width = "100%"
      mapContainer.style.height = "100%"
      container.appendChild(mapContainer)

      if (isMapboxStyle(mapStyle)) {
        loadMapboxGL().then((mapboxgl) => {
          if (destroyed || gen !== renderGeneration) {
            return
          }
          mapboxgl.accessToken = model.mapbox_api_key || ""
          try {
            map = new mapboxgl.Map({
              container: mapContainer,
              style: mapStyle,
              interactive: false,
              ...mapCamera(props.initialViewState),
            })
            syncViewHandles()
          } catch (err) {
            if (/webgl/i.test(String(err))) {
              console.warn(err)
              renderUnavailable()
            } else {
              console.error(err)
            }
          }
        }).catch((err) => console.error(err))
      } else {
        // Positioned up front rather than on deck.gl's first view state
        // change, which only comes once its WebGL device has initialized.
        try {
          map = new maplibregl.Map({
            container: mapContainer,
            style: mapStyle,
            interactive: false,
            ...mapCamera(props.initialViewState),
          })
        } catch (err) {
          if (/webgl/i.test(String(err))) {
            console.warn(err)
            renderUnavailable()
            return
          }
          throw err
        }
      }
      props.controller = props.controller ?? true
    }

    let created = null
    try {
      created = new Deck({
        ...props,
        parent: container,
        getTooltip,
        onError: (error, layer) => onDeckError(created, error, layer),
        width: "100%",
        height: "100%",
      })
    } catch (err) {
      if (/webgl/i.test(String(err))) {
        console.warn(err)
        renderUnavailable()
        return
      }
      console.error(err)
    }
    deck = created
    syncViewHandles()
  }

  function updateDeck() {
    if (!deck) {
      buildDeck()
      return
    }
    const results = jsonConverter.convert(getData())
    delete results.mapStyle
    delete results.mapProvider
    deck.setProps(results)
  }

  function resize() {
    if (deck == null) {
      return
    }
    deck.redraw(true)
    if (map) {
      map.resize()
    }
  }

  function scheduleUpdate({rebuild = false, jumpViewState = null} = {}) {
    if (rebuild) {
      pendingRebuild = true
    }
    if (jumpViewState != null) {
      pendingJumpViewState = jumpViewState
    }
    if (pendingUpdate) {
      return
    }
    pendingUpdate = true
    queueMicrotask(() => {
      pendingUpdate = false
      const doRebuild = pendingRebuild
      const jumpVs = pendingJumpViewState
      pendingRebuild = false
      pendingJumpViewState = null
      if (destroyed) {
        return
      }
      const nextMapStyleKey = JSON.stringify(model._spec?.mapStyle ?? null)
      if (doRebuild || !deck || nextMapStyleKey !== currentMapStyleKey) {
        buildDeck()
      } else {
        updateDeck()
        if (jumpVs != null) {
          jumpMap(jumpVs)
        }
      }
    })
  }

  const onSourceChange = () => scheduleUpdate()

  function connectSources(triggerUpdate = false) {
    const sources = model._data_sources || []
    for (const cds of connectedSources) {
      if (!sources.includes(cds)) {
        cds.properties.data.change.disconnect(onSourceChange)
      }
    }
    connectedSources = connectedSources.filter((cds) => sources.includes(cds))
    for (const cds of sources) {
      if (!connectedSources.includes(cds)) {
        cds.properties.data.change.connect(onSourceChange)
        connectedSources.push(cds)
      }
    }
    if (triggerUpdate) {
      scheduleUpdate()
    }
  }

  connectSources(false)
  buildDeck()

  model.on(["mapbox_api_key", "tooltips", "configuration"], () => scheduleUpdate({rebuild: true}))
  model.on("_spec", () => scheduleUpdate())
  model.on("_initial_view_state", () => scheduleUpdate({jumpViewState: model._initial_view_state}))
  model.on("_layers", () => scheduleUpdate())
  model.on("_data_sources", () => connectSources(true))
  model.on("after_layout", () => resize())
  model.on("resize", () => resize())

  model.on("remove", () => {
    destroyed = true
    for (const cds of connectedSources) {
      cds.properties.data.change.disconnect(onSourceChange)
    }
    connectedSources = []
    dispose()
  })
}
