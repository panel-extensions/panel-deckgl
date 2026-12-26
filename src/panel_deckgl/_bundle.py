"""
Decides where the frontend loads a component's compiled bundle from.

Server sessions and Jupyter with Panel's server extension load it from the
local dist directory, other notebooks and exported HTML load it from the CDN
and inline resources embed it. Development builds are never on the CDN, so
they embed it too.

This module is identical in every Panel extension that uses it.
"""
from __future__ import annotations

import hashlib
import os
import re
import typing as t
from dataclasses import dataclass
from pathlib import Path

from bokeh.embed.bundle import extension_dirs
from bokeh.settings import settings
from panel.config import config
from panel.io.resources import EXTENSION_CDN, notebook_extension_url
from panel.io.state import state
from panel.util import classproperty

if t.TYPE_CHECKING:
    from bokeh.document import Document

CDN_ROOT = "https://cdn.holoviz.org"

# The versions the release workflow uploads to the CDN, i.e. X.Y.Z optionally
# followed by a, b or rc and a number.
RELEASE_VERSION = re.compile(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?")


@dataclass(frozen=True)
class Assets:
    """The compiled files of an extension and where they are published."""

    name: str
    dist: Path
    version: str

    def __post_init__(self) -> None:
        extension_dirs[self.name] = self.dist
        if self.is_release:
            EXTENSION_CDN[self.dist] = self.cdn

    @property
    def is_release(self) -> bool:
        return bool(RELEASE_VERSION.fullmatch(self.version))

    @property
    def cdn(self) -> str:
        return f"{CDN_ROOT}/{self.name}/v{self.version}"

    @property
    def bundle(self) -> Path:
        return self.dist / f"{self.name}.bundle.js"

    def use_cdn(self, server: bool = False) -> bool:
        """Whether to load the files from the CDN instead of locally or inline."""
        if not self.is_release or server or config.autoreload:
            return False
        if notebook_extension_url(f"static/extensions/{self.name}/") is not None:
            return False
        resources = settings.resources(default="server")
        return resources == "cdn" or not (config.inline or resources == "inline")

    def url(self, path: str) -> str:
        """The CDN URL of a file in the dist directory if it applies, otherwise its local path."""
        doc = state.curdoc
        server = bool(doc and doc.session_context and doc.session_context.server_context)
        return f"{self.cdn}/{path}" if self.use_cdn(server) else str(self.dist / path)


class BundledComponent:
    """Mixin for `JSComponent` and `ReactComponent` classes which only run compiled."""

    _assets: t.ClassVar[Assets]

    @classproperty
    def _bundle_path(cls) -> os.PathLike | None:
        return cls._assets.bundle

    @classmethod
    def _esm_path(cls, compiled: bool | t.Literal["compiling"] = True) -> os.PathLike | None:
        # The sources import packages which only resolve once bundled.
        return super()._esm_path(compiled or True)

    @classmethod
    def _render_esm(cls, compiled: bool | t.Literal["compiling"] = True, server: bool = False) -> str:
        path = Path(cls._esm_path(compiled=compiled))
        if compiled == "compiling":
            return path.read_text(encoding="utf-8")
        if cls._assets.use_cdn(server):
            return f"{cls._assets.cdn}/{path.name}"
        if not server:
            return path.read_text(encoding="utf-8")
        key = str(path.stat().st_mtime) if config.autoreload else cls._assets.version
        url = ("" if state.rel_path else "./") + cls._component_resource_path(path, compiled)
        return f"{url}?{hashlib.sha256(key.encode('utf-8')).hexdigest()}"

    def _get_properties(self, doc: Document | None) -> dict[str, t.Any]:
        props = super()._get_properties(doc)
        if str(props.get("esm", "")).startswith(f"{self._assets.cdn}/"):
            # Panel only loads a bundle by URL in server sessions and from the
            # Jupyter server extension, a bundle on the CDN has to opt in.
            props.update(bundle="url", css_bundle=None, importmap={})
        return props
