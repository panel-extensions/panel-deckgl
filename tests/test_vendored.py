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
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

from panel import state
from panel.tests.util import serve_and_wait
from hostpkg._vendor.panel_deckgl import DeckGL, __version__

assert __version__ == '2.3.4rc5', __version__
bundle = Path('hostpkg/_vendor/panel_deckgl/dist/panel-deckgl.bundle.js').resolve()
assert DeckGL._bundle_path == bundle
try:
    port = serve_and_wait(DeckGL({'layers': []}))
    url = urljoin(f'http://127.0.0.1:{port}/', DeckGL._render_esm(server=True))
    with urlopen(url, timeout=10) as response:
        assert response.read() == bundle.read_bytes()
finally:
    state.reset()
"""
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, check=True, timeout=90)
