import io
import json

import numpy as np
import panel as pn
import pytest

pytest.importorskip("playwright")

from panel.tests.util import serve_component, wait_until
from PIL import Image
from playwright.sync_api import expect

from panel_deckgl import DeckGL

pytestmark = pytest.mark.ui


def _require_webgl2(page):
    if not page.evaluate("() => !!document.createElement('canvas').getContext('webgl2')"):
        pytest.skip("WebGL2 is not available in this browser")


def _red_pixels(page):
    png = page.locator(".deckgl").screenshot()
    img = np.array(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    return (img[..., 0] > 200) & (img[..., 1] < 60) & (img[..., 2] < 60)


def _blue_pixels(page):
    png = page.locator(".deckgl").screenshot()
    img = np.array(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    return (img[..., 0] < 60) & (img[..., 1] < 60) & (img[..., 2] > 200)


def test_deckgl_path_layer_equal_length_paths_issue_3953(page):
    records = [
        {"coordinates": [[6.0 + 0.1 * i, 46.0], [6.0 + 0.1 * i, 46.05], [6.05 + 0.1 * i, 46.05]]}
        for i in range(4)
    ]
    spec = {
        "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
        "mapStyle": None,
        "layers": [
            {
                "@@type": "PathLayer",
                "data": records,
                "getPath": "@@=coordinates",
                "getColor": [255, 0, 0],
                "getWidth": 20,
                "widthMinPixels": 4,
            }
        ],
    }
    pane = DeckGL(spec, height=500, width=800)

    serve_component(page, pane)
    _require_webgl2(page)

    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    red = _red_pixels(page)
    # Each path turns a right angle; flattened coordinates draw only diagonals.
    assert red.sum(axis=1).max() > 100
    assert red.sum(axis=0).max() > 150


def _basemap_center(page):
    return page.evaluate("""() => {
      const find = (views) => {
        for (const view of views) {
          if (view.deckGL) { return view }
          const child = find(view.child_views ?? [])
          if (child) { return child }
        }
      }
      const map = find(Object.values(Bokeh.index))?._map
      if (map == null) { return null }
      const {lng, lat} = map.getCenter()
      return [lng, lat, map.getZoom()]
    }""")


_CARTO_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"


def _stub_basemap_style(page):
    page.route(
        _CARTO_STYLE,
        lambda route: route.fulfill(
            content_type="application/json",
            body=json.dumps({"version": 8, "sources": {}, "layers": []}),
        ),
    )


def _basemap_spec(longitude, latitude, zoom):
    return {
        "initialViewState": {"longitude": longitude, "latitude": latitude, "zoom": zoom},
        "mapStyle": _CARTO_STYLE,
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "data": [{"p": [longitude, latitude]}],
                "getPosition": "@@=p",
                "getRadius": 1000,
            }
        ],
    }


def test_deckgl_basemap_starts_at_initial_view_state(page):
    _stub_basemap_style(page)
    pane = DeckGL(_basemap_spec(-100, 40, 3), height=400, width=600)

    serve_component(page, pane)
    _require_webgl2(page)

    wait_until(lambda: _basemap_center(page) == pytest.approx([-100, 40, 3]), page)


def test_deckgl_basemap_follows_initial_view_state_update(page):
    _stub_basemap_style(page)
    pane = DeckGL(_basemap_spec(-100, 40, 3), height=400, width=600)

    serve_component(page, pane)
    _require_webgl2(page)

    wait_until(lambda: _basemap_center(page) == pytest.approx([-100, 40, 3]), page)

    pane.object = _basemap_spec(-120, 37, 6)

    wait_until(lambda: _basemap_center(page) == pytest.approx([-120, 37, 6]), page)


_WEBGL_UNAVAILABLE = "This browser can't draw this map: WebGL is unavailable"

_SCATTER_SPEC = {
    "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
    "mapStyle": _CARTO_STYLE,
    "layers": [
        {
            "@@type": "ScatterplotLayer",
            "data": [{"p": [6.2, 46.03]}],
            "getPosition": "@@=p",
            "getFillColor": [255, 0, 0],
            "getRadius": 500,
        }
    ],
}


def _watch_errors(page):
    errors = []
    page.on("console", lambda msg: msg.type == "error" and errors.append(msg.text))
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    return errors


def _assert_unavailable_message(page, errors):
    message = page.locator(".deckgl-unavailable")
    expect(message).to_have_text(_WEBGL_UNAVAILABLE)
    expect(message).to_have_attribute("role", "status")
    assert page.locator(".deckgl canvas").count() == 0
    assert not errors


def test_deckgl_without_webgl_shows_message(browser_type, browser_type_launch_args):
    if browser_type.name != "chromium":
        pytest.skip("Only Chromium can be launched with WebGL disabled")
    args = [*browser_type_launch_args.get("args", []), "--disable-webgl", "--disable-gpu"]
    browser = browser_type.launch(**{**browser_type_launch_args, "args": args})
    try:
        page = browser.new_page()
        _stub_basemap_style(page)
        errors = _watch_errors(page)
        pane = DeckGL(_SCATTER_SPEC, height=400, width=600)
        serve_component(page, pane)
        assert not page.evaluate("() => !!document.createElement('canvas').getContext('webgl2')")
        _assert_unavailable_message(page, errors)

        pane.object = dict(_SCATTER_SPEC, initialViewState={"latitude": 47, "longitude": 7, "zoom": 9})
        page.wait_for_timeout(500)
        _assert_unavailable_message(page, errors)
        assert page.locator(".deckgl-unavailable").count() == 1
    finally:
        browser.close()


# The pane's WebGL2 probe gets a context on its first call, every later
# request gets null, simulating a browser whose GPU process refuses contexts.
_BROKEN_WEBGL = """
let webglCalls = 0
const getContext = HTMLCanvasElement.prototype.getContext
HTMLCanvasElement.prototype.getContext = function (kind, ...args) {
  if (String(kind).startsWith('webgl')) {
    return webglCalls++ === 0 ? {getExtension: () => null} : null
  }
  return getContext.call(this, kind, ...args)
}
"""


@pytest.mark.parametrize("map_style", [None, _CARTO_STYLE], ids=["no-basemap", "carto"])
def test_deckgl_device_failure_shows_message(page, map_style):
    page.add_init_script(_BROKEN_WEBGL)
    _stub_basemap_style(page)
    errors = _watch_errors(page)
    pane = DeckGL(dict(_SCATTER_SPEC, mapStyle=map_style), height=400, width=600)
    serve_component(page, pane)
    _assert_unavailable_message(page, errors)

    pane.object = dict(pane.object, initialViewState={"latitude": 47, "longitude": 7, "zoom": 9})
    page.wait_for_timeout(500)
    _assert_unavailable_message(page, errors)


_COUNT_CONTEXTS = """
window._webglContexts = []
const getContext = HTMLCanvasElement.prototype.getContext
HTMLCanvasElement.prototype.getContext = function (kind, ...args) {
  const context = getContext.call(this, kind, ...args)
  if (String(kind).startsWith('webgl') && context != null && !window._webglContexts.includes(context)) {
    window._webglContexts.push(context)
  }
  return context
}
"""

_LIVE_CONTEXTS = "() => window._webglContexts.filter((gl) => !gl.isContextLost()).length"


def test_deckgl_rerender_releases_webgl_contexts(page):
    page.add_init_script(_COUNT_CONTEXTS)
    _stub_basemap_style(page)
    pane = DeckGL(_SCATTER_SPEC, height=400, width=600)
    serve_component(page, pane)
    _require_webgl2(page)
    expect(page.locator(".deckgl canvas")).to_have_count(2)
    page.wait_for_timeout(500)
    live = page.evaluate(_LIVE_CONTEXTS)

    for i in range(20):
        with page.expect_request_finished(lambda request: request.url == _CARTO_STYLE):
            pane.tooltips = {"text": f"{i}"}
    page.wait_for_timeout(500)
    expect(page.locator(".deckgl canvas")).to_have_count(2)
    assert page.evaluate("() => window._webglContexts.length") >= live + 40
    assert page.evaluate(_LIVE_CONTEXTS) <= live


def test_deckgl_offline_renders_without_cdn(page):
    external_requests = []

    def block_external(route):
        url = route.request.url
        if not url.startswith(("http://localhost", "http://127.0.0.1", "data:", "blob:")):
            external_requests.append(url)
            route.abort()
        else:
            route.continue_()

    page.route("**/*", block_external)
    errors = _watch_errors(page)

    spec = {
        "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
        "mapStyle": None,
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "data": [{"p": [6.2, 46.03]}],
                "getPosition": "@@=p",
                "getFillColor": [255, 0, 0],
                "getRadius": 1000,
                "radiusMinPixels": 15,
            }
        ],
    }
    pane = DeckGL(spec, height=400, width=600)
    serve_component(page, pane)
    _require_webgl2(page)

    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    assert external_requests == []
    assert not errors


def test_deckgl_on_click_picks_object(page):
    events = []
    spec = {
        "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
        "mapStyle": None,
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "id": "points",
                "data": [{"p": [6.2, 46.03], "name": "Geneva Target"}],
                "getPosition": "@@=p",
                "getFillColor": [255, 0, 0],
                "getRadius": 5000,
                "radiusMinPixels": 40,
                "pickable": True,
            }
        ],
    }
    pane = DeckGL(spec, height=400, width=600, on_click=events.append)
    errors = _watch_errors(page)

    serve_component(page, pane)
    _require_webgl2(page)
    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)

    box = page.locator(".deckgl").bounding_box()
    assert box is not None
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)

    wait_until(lambda: len(events) > 0, page, timeout=10000)
    event = events[-1]
    assert event.layer == "points"
    assert event.index == 0
    assert event.object["name"] == "Geneva Target"
    assert pane.click_state == {
        "layer": "points", "index": 0, "coordinate": event.coordinate, "lngLat": event.coordinate,
    }
    assert not errors


@pytest.mark.parametrize(
    ("tooltips", "expected"),
    [
        ({"points": {"text": "{properties.label}: {name}, {name}"}}, "{name}: A$&B, A$&B"),
        ({0: {"text": "City: {name}"}}, "City: A$&B"),
        ({0: False}, None),
        ({"points": {"text": "By id"}, 0: False}, "By id"),
        ({"removed": {"text": "{name}"}}, None),
        ({"points": {"style": {"color": "red"}}}, None),
    ],
    ids=["layer-id", "layer-index", "disabled-index", "id-before-index", "unmatched", "style-only"],
)
def test_deckgl_per_layer_tooltip_and_hover_state(page, tooltips, expected):
    errors = _watch_errors(page)
    point = {"p": [6.2, 46.03], "name": "A$&B", "properties": {"label": "{name}"}}
    layer = dict(_SCATTER_SPEC["layers"][0], id="points", pickable=True, data=[point])
    pane = DeckGL(dict(_SCATTER_SPEC, layers=[layer], mapStyle=None), tooltips=tooltips)
    serve_component(page, pane)
    _require_webgl2(page)
    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    page.locator(".deckgl").hover()
    wait_until(lambda: pane.hover_state.get("layer") == "points", page)
    assert pane.hover_state["index"] == 0
    assert pane.hover_state["coordinate"] == pane.hover_state["lngLat"]
    tooltip = page.locator(".deck-tooltip")
    if expected is None:
        expect(tooltip).to_be_hidden()
    else:
        expect(tooltip).to_have_text(expected)
    assert not errors


@pytest.mark.parametrize(("key", "hovered"), [(0, "0"), ("0", "points")], ids=["index", "layer-id"])
def test_deckgl_tooltip_index_and_numeric_layer_id_are_distinct(page, key, hovered):
    """Index 0 is the first layer, while '0' is the layer with that id."""
    layer = _SCATTER_SPEC["layers"][0]
    layers = [dict(layer, id=id, pickable=id == hovered) for id in ("points", "0")]
    pane = DeckGL(dict(_SCATTER_SPEC, layers=layers, mapStyle=None), tooltips={key: {"text": "Tooltip"}})
    serve_component(page, pane)
    _require_webgl2(page)
    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    page.locator(".deckgl").hover()
    wait_until(lambda: pane.hover_state.get("layer") == hovered, page)
    expect(page.locator(".deck-tooltip")).to_be_hidden()


@pytest.mark.parametrize("interleaved", [False, True])
def test_deckgl_remove_releases_contexts_and_pending_hover(page, interleaved):
    errors = _watch_errors(page)
    page.add_init_script(_COUNT_CONTEXTS)
    page.add_init_script("""
      const schedule = window.setTimeout
      const cancel = window.clearTimeout
      window.hoverTimers = new Set()
      window.setTimeout = (fn, delay, ...args) => {
        const timer = schedule(fn, delay, ...args)
        if (delay === 60013) window.hoverTimers.add(timer)
        return timer
      }
      window.clearTimeout = (timer) => {
        window.hoverTimers.delete(timer)
        cancel(timer)
      }
    """)
    pane = DeckGL(_SCATTER_SPEC, map_style="blank", throttle={"hover": 60013}, interleaved=interleaved)
    remove = pn.widgets.Button(label="Remove")
    layout = pn.Column(remove, pane)
    remove.on_click(lambda _: layout.remove(pane))
    serve_component(page, layout)
    _require_webgl2(page)
    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    page.locator(".deckgl").evaluate("""el => {
      window._webglContexts = window._webglContexts.filter(gl => el.contains(gl.canvas))
    }""")
    assert page.evaluate(_LIVE_CONTEXTS) == (1 if interleaved else 2)
    page.locator(".deckgl").hover()
    page.wait_for_function("() => window.hoverTimers.size > 0")
    page.get_by_role("button", name="Remove").click()
    expect(page.locator(".deckgl")).to_have_count(0)
    assert page.evaluate(_LIVE_CONTEXTS) == 0
    assert page.evaluate("() => window.hoverTimers.size") == 0
    assert not errors


def test_deckgl_camera_fly_to_fit_bounds_and_writable_view_state(page):
    errors = _watch_errors(page)
    spec = {
        "initialViewState": {"longitude": -100, "latitude": 40, "zoom": 3},
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "data": [{"p": [-100, 40]}],
                "getPosition": "@@=p",
                "getRadius": 1000,
            }
        ],
    }
    pane = DeckGL(spec, map_style="blank", height=400, width=600)
    serve_component(page, pane)
    _require_webgl2(page)

    wait_until(lambda: _basemap_center(page) == pytest.approx([-100, 40, 3], abs=1e-2), page)

    # Writable view_state moves the camera and basemap directly.
    pane.view_state = {"longitude": -122.4, "latitude": 37.77, "zoom": 10}
    wait_until(lambda: _basemap_center(page) == pytest.approx([-122.4, 37.77, 10], abs=1e-2), page)

    # fly_to animates the camera and updates view_state.
    pane.fly_to(2.35, 48.85, zoom=8, duration=150)
    wait_until(lambda: _basemap_center(page) == pytest.approx([2.35, 48.85, 8], abs=0.1), page, timeout=10000)
    wait_until(
        lambda: pane.view_state.get("longitude") is not None
        and abs(pane.view_state["longitude"] - 2.35) < 0.2,
        page,
        timeout=10000,
    )

    # fit_bounds frames the requested geographic box.
    pane.fit_bounds([6.0, 46.0, 6.4, 46.2], padding=20, duration=0)
    wait_until(
        lambda: _basemap_center(page) is not None
        and abs(_basemap_center(page)[0] - 6.2) < 0.1
        and abs(_basemap_center(page)[1] - 46.1) < 0.1,
        page,
        timeout=10000,
    )
    assert not errors


def test_deckgl_interleaved_maplibre_overlay(page):
    errors = _watch_errors(page)
    spec = {
        "initialViewState": {"longitude": 6.2, "latitude": 46.03, "zoom": 11},
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "id": "interleaved-pts",
                "data": [{"p": [6.2, 46.03]}],
                "getPosition": "@@=p",
                "getFillColor": [255, 0, 0],
                "getRadius": 2000,
                "radiusMinPixels": 20,
            }
        ],
    }
    pane = DeckGL(spec, map_style="blank", interleaved=True, height=400, width=600)
    serve_component(page, pane)
    _require_webgl2(page)

    # Interleaved mode shares MapLibre's single WebGL canvas.
    expect(page.locator(".deckgl canvas")).to_have_count(1)
    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)

    pane.fly_to(7.0, 47.0, zoom=9, duration=0)
    wait_until(lambda: _basemap_center(page) == pytest.approx([7.0, 47.0, 9], abs=1e-2), page)
    wait_until(
        lambda: pane.view_state.get("longitude") is not None
        and abs(pane.view_state["longitude"] - 7.0) < 0.1,
        page,
        timeout=10000,
    )
    assert not errors


def test_deckgl_stream_and_patch_updates_canvas(page):
    errors = _watch_errors(page)
    spec = {
        "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
        "mapStyle": None,
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "id": "live-pts",
                "data": [{"p": [0.0, 0.0], "color": [0, 255, 0]}],
                "getPosition": "@@=p",
                "getFillColor": "@@=color",
                "getRadius": 2000,
                "radiusMinPixels": 25,
            }
        ],
    }
    pane = DeckGL(spec, height=400, width=600)
    serve_component(page, pane)
    _require_webgl2(page)
    expect(page.locator(".deckgl canvas")).to_have_count(1)
    page.wait_for_timeout(500)
    assert not _red_pixels(page).any()

    # Stream a red point into view.
    pane.stream({"p": [[6.2, 46.03]], "color": [[255, 0, 0]]}, layer="live-pts")
    wait_until(lambda: _red_pixels(page).any(), page, timeout=10000)

    # Patch the streamed point's color from red to blue.
    pane.patch({"color": [(1, [0, 0, 255])]}, layer="live-pts")
    wait_until(lambda: _blue_pixels(page).any() and not _red_pixels(page).any(), page, timeout=10000)
    assert not errors


def test_deckgl_binary_attributes_render(page):
    errors = _watch_errors(page)
    positions = np.array([[6.2, 46.03]], dtype=np.float32)
    colors = np.array([[255, 0, 0, 255]], dtype=np.uint8)
    radii = np.array([2000.0], dtype=np.float32)

    spec = {
        "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
        "mapStyle": None,
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "data": {
                    "length": 1,
                    "attributes": {
                        "getPosition": {"value": positions, "size": 2},
                        "getFillColor": {"value": colors, "size": 4},
                        "getRadius": {"value": radii, "size": 1},
                    },
                },
                "radiusMinPixels": 25,
            }
        ],
    }
    pane = DeckGL(spec, height=400, width=600)
    serve_component(page, pane)
    _require_webgl2(page)

    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    assert not errors


def test_deckgl_geodataframe_and_polars_render(page):
    gpd = pytest.importorskip("geopandas")
    pl = pytest.importorskip("polars")
    from shapely.geometry import Polygon

    errors = _watch_errors(page)
    poly = Polygon([(6.15, 46.01), (6.19, 46.01), (6.19, 46.05), (6.15, 46.05)])
    gdf = gpd.GeoDataFrame({"name": ["Zone"]}, geometry=[poly], crs="EPSG:4326")
    pl_df = pl.DataFrame({"lng": [6.23], "lat": [46.03]})

    spec = {
        "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
        "mapStyle": None,
        "layers": [
            {
                "@@type": "GeoJsonLayer",
                "data": gdf,
                "filled": True,
                "getFillColor": [255, 0, 0, 255],
            },
            {
                "@@type": "ScatterplotLayer",
                "data": pl_df,
                "getPosition": "@@=[lng, lat]",
                "getFillColor": [0, 0, 255],
                "getRadius": 1500,
                "radiusMinPixels": 20,
            },
        ],
    }
    pane = DeckGL(spec, height=400, width=600)
    serve_component(page, pane)
    _require_webgl2(page)

    wait_until(lambda: _red_pixels(page).any() and _blue_pixels(page).any(), page, timeout=15000)
    assert not errors


def test_deckgl_save_inline_offline(page, tmp_path):
    spec = {
        "initialViewState": {"latitude": 46.03, "longitude": 6.2, "zoom": 11},
        "mapStyle": None,
        "layers": [
            {
                "@@type": "ScatterplotLayer",
                "data": [{"p": [6.2, 46.03]}],
                "getPosition": "@@=p",
                "getFillColor": [255, 0, 0],
                "getRadius": 2000,
                "radiusMinPixels": 25,
            }
        ],
    }
    pane = DeckGL(spec, height=400, width=600)
    out = tmp_path / "deckgl_inline.html"
    pane.save(str(out), resources="inline")

    external_requests = []

    def block_external(route):
        url = route.request.url
        if not url.startswith(("file://", "data:", "blob:")):
            external_requests.append(url)
            route.abort()
        else:
            route.continue_()

    page.route("**/*", block_external)
    errors = _watch_errors(page)
    page.goto(out.as_uri())
    _require_webgl2(page)

    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    assert external_requests == []
    assert not errors
