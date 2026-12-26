import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest


@pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("npm", "esbuild"))
    or not all(importlib.util.find_spec(pkg) for pkg in ("hatchling", "hatch_vcs")),
    reason="Building the wheel requires npm, esbuild, hatchling and hatch-vcs",
)
def test_vendored_wheel(tmp_path):
    """The unpacked package must not depend on a top-level installation or its metadata."""
    root = Path(__file__).parents[1]
    project = tmp_path / "project"
    shutil.copytree(root / "src", project / "src", ignore=shutil.ignore_patterns("dist", "_version.py", "__pycache__"))
    for name in ("pyproject.toml", "hatch_build.py", "README.md", "LICENSE.txt"):
        shutil.copy(root / name, project)
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel"],
        cwd=project, check=True, env={**os.environ, "SETUPTOOLS_SCM_PRETEND_VERSION": "2.3.4rc5"},
    )
    wheel = project / "dist" / "panel_deckgl-2.3.4rc5-py3-none-any.whl"
    with ZipFile(wheel) as archive:
        archive.extractall(tmp_path / "hostpkg" / "_vendor", [name for name in archive.namelist() if name.startswith("panel_deckgl/")])

    code = """
import sys
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

class BlockStandalone:
    def find_spec(self, fullname, path, target=None):
        if fullname == 'panel_deckgl':
            raise ModuleNotFoundError(fullname)

    def find_distributions(self, context):
        if context.name in ('panel-deckgl', 'panel_deckgl'):
            raise PackageNotFoundError(context.name)
        return ()

sys.path[:] = [p for p in sys.path if Path(p).resolve() != Path(sys.argv[1])]
sys.meta_path.insert(0, BlockStandalone())

from panel import state
from panel.tests.util import serve_and_wait
from hostpkg._vendor.panel_deckgl import DeckGL, __version__

assert __version__ == '2.3.4rc5', __version__
dist = Path('hostpkg/_vendor/panel_deckgl/dist').resolve()
bundle = dist / 'panel-deckgl.bundle.js'
css = dist / 'css/maplibre-gl.css'
assert DeckGL._bundle_path == bundle
assert DeckGL._stylesheets == [str(css)]
try:
    port = serve_and_wait(DeckGL({'layers': []}))
    for path, asset in [
        (DeckGL._render_esm(server=True), bundle),
        ('static/extensions/panel-deckgl/css/maplibre-gl.css', css),
    ]:
        with urlopen(urljoin(f'http://127.0.0.1:{port}/', path), timeout=10) as response:
            assert response.read() == asset.read_bytes()
    assert 'panel_deckgl' not in sys.modules
finally:
    state.reset()
"""
    env = {k: v for k, v in os.environ.items() if k not in ("BOKEH_RESOURCES", "PANEL_DECKGL_CDN_ROOT")}
    subprocess.run(
        [sys.executable, "-c", code, str(root.resolve() / "src")],
        cwd=tmp_path, check=True, timeout=90, env={**env, "PANEL_INLINE": "true"},
    )
