import pytest

pytest.importorskip("playwright")

from panel.config import config
from panel.tests.util import wait_until

from panel_deckgl import DeckGL, panes
from panel_deckgl.panes import CDN_BASE, CDN_DIST, DIST_PATH

from .test_deckgl import _red_pixels, _require_webgl2, _watch_errors

pytestmark = pytest.mark.ui

SPEC = {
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

CONTENT_TYPES = {".js": "text/javascript", ".css": "text/css"}


@pytest.fixture
def release(monkeypatch):
    monkeypatch.setattr(panes, "IS_RELEASE", True)
    monkeypatch.setenv("PANEL_INLINE", "false")
    monkeypatch.setattr(config, "autoreload", False)


def _serve_cdn_from_dist(page):
    """Answer requests to the CDN directory of this version with the local dist files."""
    requested = []

    def handle(route):
        url = route.request.url
        rel = url.removeprefix(f"{CDN_BASE}/").split("?")[0]
        path = DIST_PATH / rel
        requested.append(rel)
        if not path.is_file():
            route.fulfill(status=404)
            return
        route.fulfill(
            status=200,
            body=path.read_bytes(),
            headers={"Content-Type": CONTENT_TYPES[path.suffix], "Access-Control-Allow-Origin": "*"},
        )

    page.route(f"{CDN_BASE}/**", handle)
    return requested


def test_save_cdn_loads_bundle_and_css_from_cdn(page, tmp_path, release):
    out = tmp_path / "deckgl_cdn.html"
    DeckGL(SPEC, height=400, width=600).save(str(out), resources="cdn")
    html = out.read_text(encoding="utf-8")
    assert CDN_DIST in html

    requested = _serve_cdn_from_dist(page)
    errors = _watch_errors(page)
    page.goto(out.as_uri())
    _require_webgl2(page)

    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    assert "panel-deckgl.bundle.js" in requested
    assert "css/maplibre-gl.css" in requested
    assert not errors


def test_save_inline_does_not_reference_cdn(page, tmp_path, release):
    out = tmp_path / "deckgl_inline.html"
    DeckGL(SPEC, height=400, width=600).save(str(out), resources="inline")
    assert CDN_BASE not in out.read_text(encoding="utf-8")

    requested = _serve_cdn_from_dist(page)
    errors = _watch_errors(page)
    page.goto(out.as_uri())
    _require_webgl2(page)

    wait_until(lambda: _red_pixels(page).any(), page, timeout=15000)
    assert requested == []
    assert not errors
