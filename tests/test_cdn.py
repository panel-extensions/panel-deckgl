import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from panel.config import config
from panel.io.resources import EXTENSION_CDN

from panel_deckgl import DeckGL
from panel_deckgl.panes import DIST_PATH, MAPLIBRE_CSS_FILE

from .test_custom_layers import MODULE_SOURCE, dist_package, jupyter_endpoint, module_file  # noqa: F401

BUILD_WORKFLOW = Path(__file__).parent.parent / ".github" / "workflows" / "build.yml"

CDN_BASE = "https://cdn.holoviz.org/panel-deckgl/v0.1.0"
CDN_DIST = f"{CDN_BASE}/panel-deckgl.bundle.js"
CDN_CSS = f"{CDN_BASE}/{MAPLIBRE_CSS_FILE}"

SPEC = {"layers": [{"@@type": "ScatterplotLayer", "id": "points", "data": [{"p": [0, 0]}], "getPosition": "@@=p"}]}


@pytest.fixture
def dev(bundle_version):
    return bundle_version("0.1.0.post1.dev2+g1234567")


@pytest.fixture(autouse=True)
def resources(monkeypatch):
    """Render like a released Panel in a plain notebook unless a test says otherwise."""
    monkeypatch.setenv("PANEL_INLINE", "false")
    monkeypatch.delenv("BOKEH_RESOURCES", raising=False)
    monkeypatch.setattr(config, "autoreload", False)


def _stylesheet_urls(model):
    urls = [getattr(sts, "url", sts) for sts in model.stylesheets]
    return [url for url in urls if isinstance(url, str)]


def _uses_cdn(model):
    return model.esm == CDN_DIST


def test_dev_version_notebook_inlines_bundle(dev, document, comm):
    model = DeckGL(SPEC).get_root(document, comm=comm)
    assert not _uses_cdn(model)
    assert model.bundle not in (None, "url")
    assert dev.cdn not in json.dumps(_stylesheet_urls(model))


def test_release_notebook_loads_bundle_from_cdn(release, document, comm):
    model = DeckGL(SPEC).get_root(document, comm=comm)
    assert model.esm == CDN_DIST
    assert model.bundle == "url"
    assert model.importmap == {}
    assert model.css_bundle is None
    assert CDN_CSS in _stylesheet_urls(model)


def test_release_notebook_inline_inlines_bundle(release, document, comm, monkeypatch):
    monkeypatch.setenv("PANEL_INLINE", "true")
    model = DeckGL(SPEC).get_root(document, comm=comm)
    assert not _uses_cdn(model)
    assert model.bundle not in (None, "url")
    assert CDN_CSS not in _stylesheet_urls(model)


def test_release_autoreload_does_not_use_cdn(release, document, comm, monkeypatch):
    monkeypatch.setattr(config, "autoreload", True)
    assert not release.use_cdn()
    assert DeckGL._stylesheets == [str(DIST_PATH / MAPLIBRE_CSS_FILE)]
    assert DeckGL._render_esm(compiled=True) != CDN_DIST


@pytest.mark.parametrize("version", ["0.1.0", "0.1.0.dev1"])
def test_jupyter_endpoint_serves_bundle(bundle_version, version, jupyter_endpoint, document, comm):  # noqa: F811
    bundle_version(version)
    model = DeckGL(SPEC).get_root(document, comm=comm)
    assert model.bundle == "url"
    assert model.esm.startswith("http://localhost:8888/panel-preview/static/extensions/panel-deckgl/panel-deckgl.bundle.js?")
    assert CDN_CSS not in _stylesheet_urls(model)


@pytest.mark.parametrize("version", ["0.1.0", "0.1.0.dev1"])
def test_server_serves_local_bundle(bundle_version, version, server_document):
    bundle_version(version)
    model = DeckGL(SPEC).get_root(server_document)
    assert model.bundle == "url"
    assert model.esm.startswith("./static/extensions/panel-deckgl/panel-deckgl.bundle.js?")
    stylesheets = _stylesheet_urls(model)
    assert CDN_CSS not in stylesheets
    assert any(url.startswith("static/extensions/panel-deckgl/css/maplibre-gl.css") for url in stylesheets)


def test_release_server_with_cdn_resources_serves_local_bundle(release, server_document, monkeypatch):
    monkeypatch.setenv("BOKEH_RESOURCES", "cdn")
    model = DeckGL(SPEC).get_root(server_document)
    assert model.esm.startswith("./static/extensions/panel-deckgl/panel-deckgl.bundle.js?")


def test_release_compiling_renders_source(release):
    assert DeckGL._render_esm(compiled="compiling") != CDN_DIST


@pytest.mark.parametrize("inline", ["true", "false"])
def test_release_save_cdn_references_cdn(release, tmp_path, monkeypatch, inline):
    monkeypatch.setenv("PANEL_INLINE", inline)
    out = tmp_path / "cdn.html"
    DeckGL(SPEC).save(str(out), resources="cdn")
    html = out.read_text(encoding="utf-8")
    assert CDN_DIST in html
    assert CDN_CSS in html
    assert "maplibregl-map" not in html


def test_release_save_inline_embeds_bundle(release, tmp_path):
    out = tmp_path / "inline.html"
    DeckGL(SPEC).save(str(out), resources="inline")
    html = out.read_text(encoding="utf-8")
    assert CDN_BASE not in html
    assert "maplibregl-map" in html


@pytest.mark.parametrize("mode", ["inline", "cdn"])
def test_dev_save_embeds_bundle(dev, tmp_path, mode):
    out = tmp_path / "dev.html"
    DeckGL(SPEC).save(str(out), resources=mode)
    html = out.read_text(encoding="utf-8")
    assert dev.cdn not in html
    assert "maplibregl-map" in html


def test_release_cdn_mode_inlines_layer_module_file(release, document, comm, module_file):  # noqa: F811
    DeckGL.register_layer_module("test-cdn-file", module_file)
    DeckGL.register_layer_module("test-cdn-url", "https://example.com/layers.js")
    try:
        model = DeckGL(SPEC).get_root(document, comm=comm)
    finally:
        DeckGL.unregister_layer_module("test-cdn-url")
    assert _uses_cdn(model)
    specs = {spec["name"]: spec for spec in model.data._layer_modules}
    assert specs["test-cdn-file"]["source"] == MODULE_SOURCE
    assert specs["test-cdn-url"]["url"] == "https://example.com/layers.js"


def test_release_save_cdn_inlines_layer_module(release, tmp_path, module_file):  # noqa: F811
    DeckGL.register_layer_module("test-cdn-save", module_file)
    out = tmp_path / "cdn.html"
    DeckGL(SPEC).save(str(out), resources="cdn")
    html = out.read_text(encoding="utf-8")
    assert CDN_DIST in html
    assert "return {classes: {}}" in html


def test_release_server_serves_extension_layer_module(release, server_document, dist_package):  # noqa: F811
    DeckGL.register_layer_module("test-cdn-served", dist_package)
    model = DeckGL(SPEC).get_root(server_document)
    (spec,) = model.data._layer_modules
    assert spec["url"].startswith("./static/extensions/pdg-test-layers/echo_layer.js?v=")


def _tag_patterns():
    """The release tag patterns of the build workflow as regular expressions."""
    text = BUILD_WORKFLOW.read_text(encoding="utf-8")
    globs = re.findall(r'^\s+- "(v[^"]+)"$', text.split("tags:", 1)[1].split("\n\n", 1)[0], re.MULTILINE)
    assert globs
    return [re.compile(glob.replace(".", r"\.")) for glob in globs]


@pytest.mark.parametrize("version", ["0.1.0", "0.1.0a1", "0.1.0b2", "0.1.0rc1", "1.10.12"])
def test_release_version_cdn_directory_matches_tag(bundle_version, version):
    tag = f"v{version}"
    assert any(pattern.fullmatch(tag) for pattern in _tag_patterns())
    assets = bundle_version(version)
    assert assets.is_release
    assert assets.cdn == f"https://cdn.holoviz.org/panel-deckgl/{tag}"
    assert EXTENSION_CDN[DIST_PATH] == assets.cdn


@pytest.mark.parametrize("version", [
    "0.0.post1.dev7+g221e10502",
    "0.1.dev3+g1234567",
    "0.1.0.post2+g1234567",
    "0.1.0rc1.post2+g1234567",
    "0.1.1.dev0",
    "0.0.0+unknown",
])
def test_dev_version_never_uses_cdn(bundle_version, version):
    assert not bundle_version(version).is_release
    assert DIST_PATH not in EXTENSION_CDN


def test_cdn_root_override():
    code = """
import sys, types
module = types.ModuleType("panel_deckgl.__version")
module.__version__ = "0.1.0"
sys.modules[module.__name__] = module
from panel.io.resources import EXTENSION_CDN
from pyviz_comms import Comm
from panel_deckgl.panes import ASSETS, DeckGL
assert ASSETS.cdn == "https://mirror.example.com/panel-deckgl/v0.1.0"
assert EXTENSION_CDN[ASSETS.dist] == ASSETS.cdn
model = DeckGL().get_root(comm=Comm())
assert model.bundle == "url"
assert model.esm == f"{ASSETS.cdn}/panel-deckgl.bundle.js"
assert f"{ASSETS.cdn}/css/maplibre-gl.css" in [getattr(s, "url", s) for s in model.stylesheets]
"""
    env = {**os.environ, "PANEL_DECKGL_CDN_ROOT": "https://mirror.example.com/panel-deckgl/v"}
    subprocess.run([sys.executable, "-c", code], env=env, check=True)
