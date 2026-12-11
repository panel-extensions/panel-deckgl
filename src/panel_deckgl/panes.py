"""
DeckGL pane built on Panel's JSComponent, deck.gl 9, and MapLibre GL 5.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import typing as t
from collections import defaultdict
from pathlib import Path

import bokeh.core.properties as bp
import numpy as np
import param
from bokeh.core.serialization import Serializer
from bokeh.embed.bundle import extension_dirs
from bokeh.models import ColumnDataSource
from panel.config import config
from panel.custom import JSComponent
from panel.io.document import hold
from panel.io.state import state
from panel.pane.base import Pane
from panel.util import classproperty, is_dataframe

from .__version import __version__

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from bokeh.document import Document
    from bokeh.model import Model

DECKGL_VERSION = "9.4.2"
MAPLIBRE_VERSION = "5.24.1"
LOADERS_VERSION = "4.5.5"

BASE_PATH = Path(__file__).parent
DIST_PATH = BASE_PATH / "dist"
MODELS_PATH = BASE_PATH / "models"

extension_dirs["panel-deckgl"] = DIST_PATH

_STRETCH_WIDTH = ("stretch_width", "stretch_both", "scale_width", "scale_both")
_STRETCH_HEIGHT = ("stretch_height", "stretch_both", "scale_height", "scale_both")


def lower_camel_case_keys(attrs: dict[str, t.Any]) -> None:
    """
    Convert all snake_case keys in a dictionary to lowerCamelCase in place.
    """
    for snake_key in list(attrs.keys()):
        if "_" not in snake_key:
            continue
        camel_key = lower_first_letter(to_camel_case(snake_key))
        attrs[camel_key] = attrs.pop(snake_key)


def to_camel_case(snake_case: str) -> str:
    """
    Convert a snake_case string to CamelCase.
    """
    output_str = ""
    should_upper_case = False
    for c in snake_case:
        if c == "_":
            should_upper_case = True
            continue
        output_str = output_str + c.upper() if should_upper_case else output_str + c
        should_upper_case = False
    return output_str


def lower_first_letter(s: str) -> str:
    return s[:1].lower() + s[1:] if s else ""


def recurse_data(data: t.Any) -> t.Any:
    if hasattr(data, "to_json"):
        data = data.__dict__
    if isinstance(data, dict):
        data = dict(data)
        lower_camel_case_keys(data)
        data = {
            k: recurse_data(v) if k != "data" else v
            for k, v in data.items()
        }
    elif isinstance(data, list):
        data = [recurse_data(d) for d in data]
    return data


class DeckGL(JSComponent, Pane):
    """
    The `DeckGL` pane renders Deck.gl JSON specifications as well as
    PyDeck plots inside Panel.

    Reference: https://panel-extensions.github.io/panel-deckgl/

    :Example:

    >>> DeckGL(some_deckgl_dict_or_pydeck_object, height=600)
    """

    mapbox_api_key = param.String(default=None, doc="""
        The MapBox API key if not supplied by a PyDeck object.""")

    tooltips = param.ClassSelector(default=True, class_=(bool, dict), doc="""
        Whether to enable tooltips or a dict specifying tooltip formatting.""")

    configuration = param.String(default="", doc="""
        Custom configuration dictionary as a JSON/JS string.""")

    click_state = param.Dict(default={}, doc="""
        Contains the last click event on the DeckGL plot.""")

    hover_state = param.Dict(default={}, doc="""
        The current hover state of the DeckGL plot.""")

    view_state = param.Dict(default={}, doc="""
        The current view state of the DeckGL plot.""")

    throttle = param.Dict(default={"view": 200, "hover": 200}, doc="""
        Throttling timeout (in milliseconds) for view state and hover
        events sent from the frontend.""")

    _spec = param.Dict(default={}, precedence=-1, doc="Top-level Deck.gl JSON specification.")

    _layers = param.List(default=[], precedence=-1, doc="Normalized Deck.gl layer specifications.")

    _initial_view_state = param.Dict(default={}, precedence=-1, doc="Initial camera view state.")

    _data_sources = param.List(default=[], precedence=-1, doc="ColumnDataSources for layer data.")

    _bundle = DIST_PATH / "panel-deckgl.bundle.js"

    _esm = MODELS_PATH / "deckgl.js"

    _esm_shared = {"tooltips": MODELS_PATH / "tooltips.js"}

    _stylesheets = [str(DIST_PATH / "css" / "maplibre-gl.css")]

    _importmap = {
        "imports": {
            "@deck.gl/core": f"https://cdn.jsdelivr.net/npm/@deck.gl/core@{DECKGL_VERSION}",
            "@deck.gl/layers": f"https://cdn.jsdelivr.net/npm/@deck.gl/layers@{DECKGL_VERSION}",
            "@deck.gl/aggregation-layers": f"https://cdn.jsdelivr.net/npm/@deck.gl/aggregation-layers@{DECKGL_VERSION}",
            "@deck.gl/geo-layers": f"https://cdn.jsdelivr.net/npm/@deck.gl/geo-layers@{DECKGL_VERSION}",
            "@deck.gl/mesh-layers": f"https://cdn.jsdelivr.net/npm/@deck.gl/mesh-layers@{DECKGL_VERSION}",
            "@deck.gl/extensions": f"https://cdn.jsdelivr.net/npm/@deck.gl/extensions@{DECKGL_VERSION}",
            "@deck.gl/json": f"https://cdn.jsdelivr.net/npm/@deck.gl/json@{DECKGL_VERSION}",
            "@deck.gl/mapbox": f"https://cdn.jsdelivr.net/npm/@deck.gl/mapbox@{DECKGL_VERSION}",
            "@deck.gl/carto": f"https://cdn.jsdelivr.net/npm/@deck.gl/carto@{DECKGL_VERSION}",
            "@loaders.gl/core": f"https://cdn.jsdelivr.net/npm/@loaders.gl/core@{LOADERS_VERSION}",
            "@loaders.gl/csv": f"https://cdn.jsdelivr.net/npm/@loaders.gl/csv@{LOADERS_VERSION}",
            "@loaders.gl/json": f"https://cdn.jsdelivr.net/npm/@loaders.gl/json@{LOADERS_VERSION}",
            "@loaders.gl/3d-tiles": f"https://cdn.jsdelivr.net/npm/@loaders.gl/3d-tiles@{LOADERS_VERSION}",
            "maplibre-gl": f"https://cdn.jsdelivr.net/npm/maplibre-gl@{MAPLIBRE_VERSION}",
        }
    }

    _rename: t.ClassVar[Mapping[str, str | None]] = {
        "object": None,
    }

    _rerender_params: t.ClassVar[list[str]] = ["object"]

    _pydeck_encoders_are_added: t.ClassVar[bool] = False

    _updates: t.ClassVar[bool] = True

    priority: t.ClassVar[float | bool | None] = None

    def __init__(self, object: t.Any = None, **params: t.Any) -> None:
        super().__init__(object=object, **params)

    @classmethod
    def _esm_path(cls, compiled: bool | t.Literal["compiling"] = True) -> os.PathLike | None:
        return super()._esm_path(compiled or True)

    @classmethod
    def _render_esm(cls, compiled: bool | t.Literal["compiling"] = True, server: bool = False):
        esm_path = cls._esm_path(compiled=compiled)
        if esm_path is None:
            raise ValueError(f"{cls.__name__}._esm was found empty.")
        esm_file = Path(esm_path)
        if compiled != "compiling" and server:
            esm = ("" if state.rel_path else "./") + cls._component_resource_path(esm_file, compiled)
            if config.autoreload:
                esm_hash = hashlib.sha256(str(esm_file.stat().st_mtime).encode("utf-8")).hexdigest()
            else:
                esm_hash = hashlib.md5(__version__.encode("utf-8")).hexdigest()
            return f"{esm}?{esm_hash}"
        return esm_file.read_text(encoding="utf-8")

    @classproperty
    def _bundle_path(cls) -> os.PathLike | None:
        return cls._bundle

    @property
    def _synced_params(self) -> list[str]:
        ignored = ["name", "default_layout", "loading", "background", "object"]
        return [p for p in self.param if p not in ignored]

    @property
    def _linkable_params(self) -> list[str]:
        return [
            p
            for p in self._synced_params
            if not p.startswith("_") and self._property_mapping.get(p, False) is not None
        ]

    @classmethod
    def applies(cls, object: t.Any) -> float | bool | None:
        if cls.is_pydeck(object):
            return 0.8
        elif isinstance(object, (dict, str)):
            return 0
        return False

    @classmethod
    def is_pydeck(cls, obj: t.Any) -> bool:
        if "pydeck" in sys.modules:
            import pydeck

            return isinstance(obj, pydeck.bindings.deck.Deck)
        return False

    @classmethod
    def _process_data(cls, data: list[dict[str, t.Any]]) -> dict[str, np.ndarray]:
        columns: dict[str, list[t.Any]] = defaultdict(list)
        for d in data:
            for col, val in d.items():
                columns[col].append(val)
        return {col: cls._to_array(vals) for col, vals in columns.items()}

    @classmethod
    def _to_array(cls, vals: list[t.Any]) -> np.ndarray:
        # np.asarray merges equal-length nested sequences (e.g. paths) into
        # one dense array and raises for ragged ones, losing the per-row structure.
        if any(
            isinstance(v, (list, tuple, np.ndarray))
            and len(v)
            and isinstance(v[0], (list, tuple, np.ndarray))
            for v in vals
        ):
            array = np.empty(len(vals), dtype=object)
            for i, v in enumerate(vals):
                array[i] = v
            return array
        return np.asarray(vals)

    @classmethod
    def _update_sources(cls, json_data: dict[str, t.Any], sources: list[ColumnDataSource]) -> None:
        layers = json_data.get("layers", [])

        source_columns: dict[tuple[str, ...], list[tuple[int, ColumnDataSource]]] = defaultdict(list)
        for i, source in enumerate(sources):
            key = tuple(sorted(str(k) for k in source.data.keys()))
            source_columns[key].append((i, source))

        unprocessed: list[tuple[dict[str, t.Any], dict[str, t.Any]]] = []
        unused = list(sources)
        for layer in layers:
            data = layer.get("data")
            if is_dataframe(data):
                data = ColumnDataSource.from_df(data)
            elif isinstance(data, list) and data and isinstance(data[0], dict):
                data = cls._process_data(data)
            else:
                continue

            key = tuple(sorted(str(k) for k in data.keys()))
            existing = source_columns.get(key)
            if existing:
                index, cds = existing.pop(0)
                layer["data"] = index
                updates = {}
                for col, values in data.items():
                    if not np.array_equal(data[col], cds.data[col]):
                        updates[col] = values
                if updates:
                    cds.data.update(updates)
                unused.remove(cds)
            else:
                unprocessed.append((layer, data))

        for layer, data in unprocessed:
            if unused:
                cds = unused.pop()
                cds.data = data
            else:
                cds = ColumnDataSource(data)
                sources.append(cds)
            layer["data"] = sources.index(cds)

    @classmethod
    def _add_pydeck_encoders(cls) -> None:
        if cls._pydeck_encoders_are_added or "pydeck" not in sys.modules:
            return

        from pydeck.types import Function, String

        def pydeck_string_encoder(obj, serializer):
            return obj.value

        def pydeck_function_encoder(obj, serializer):
            return obj.serialize()

        Serializer._encoders[String] = pydeck_string_encoder
        Serializer._encoders[Function] = pydeck_function_encoder
        cls._pydeck_encoders_are_added = True

    def _transform_deck_object(self, obj: t.Any):
        data = dict(obj.__dict__)
        mapbox_api_key = data.pop("mapbox_key", "") or self.mapbox_api_key
        deck_widget = data.pop("deck_widget", None)

        if isinstance(self.tooltips, dict) or deck_widget is None:
            if "_tooltip" in data:
                tooltip = data["_tooltip"]
            else:
                tooltip = self.tooltips
        else:
            tooltip = deck_widget.tooltip

        if self.configuration:
            configuration = self.configuration
        elif deck_widget:
            configuration = deck_widget.configuration or ""
        else:
            import pydeck as pdk

            configuration = pdk.settings.configuration or ""

        data = {k: v for k, v in recurse_data(data).items() if v is not None}

        if "initialViewState" in data:
            data["initialViewState"] = {
                k: v for k, v in data["initialViewState"].items() if v is not None
            }

        self._add_pydeck_encoders()

        return data, tooltip, configuration, mapbox_api_key

    def _transform_object(self, obj: t.Any) -> dict[str, t.Any]:
        if obj is None:
            data: dict[str, t.Any] = {}
            mapbox_api_key = self.mapbox_api_key
            tooltip = self.tooltips
            configuration = self.configuration
        elif isinstance(obj, (str, dict)):
            if isinstance(obj, str):
                data = json.loads(obj)
            else:
                data = dict(obj)
                data["layers"] = [dict(layer) for layer in data.get("layers", [])]
            mapbox_api_key = self.mapbox_api_key
            tooltip = self.tooltips
            configuration = self.configuration
        else:
            data, tooltip, configuration, mapbox_api_key = self._transform_deck_object(obj)

        for view in data.get("views", []):
            if view.get("width", False) is None:
                view.pop("width")
            if view.get("height", False) is None:
                view.pop("height")

        return {
            "data": data,
            "tooltip": tooltip,
            "configuration": configuration,
            "mapbox_api_key": mapbox_api_key or "",
        }

    def _get_properties(self, doc: Document | None) -> dict[str, t.Any]:
        props = super()._get_properties(doc)
        transformed = self._transform_object(self.object)
        spec = transformed.pop("data")
        sources: list[ColumnDataSource] = []
        self._update_sources(spec, sources)
        layers = spec.pop("layers", [])
        initial_view_state = spec.pop("initialViewState", {})

        data_model = props["data"]
        data_model._spec = spec
        data_model._layers = layers
        data_model._initial_view_state = initial_view_state
        data_model._data_sources = sources
        data_model.tooltips = transformed["tooltip"]
        data_model.configuration = transformed["configuration"]
        data_model.mapbox_api_key = transformed["mapbox_api_key"]

        sizing_mode = props.get("sizing_mode") or self.sizing_mode
        if props.get("width") is None and sizing_mode not in _STRETCH_WIDTH:
            props["width"] = 600
        if props.get("height") is None and sizing_mode not in _STRETCH_HEIGHT:
            props["height"] = 400
        return props

    def _update(self, ref: str | None = None, model: Model | None = None) -> None:
        if model is None:
            return
        transformed = self._transform_object(self.object)
        spec = transformed.pop("data")
        data_model = model.data  # type: ignore[attr-defined]
        sources = list(data_model._data_sources)
        self._update_sources(spec, sources)
        layers = spec.pop("layers", [])
        initial_view_state = spec.pop("initialViewState", {})

        updates = {
            "_spec": spec,
            "_layers": layers,
            "_initial_view_state": initial_view_state,
            "_data_sources": sources,
            "tooltips": transformed["tooltip"],
            "configuration": transformed["configuration"],
            "mapbox_api_key": transformed["mapbox_api_key"],
        }
        doc = model.document
        if doc is not None:
            with hold(doc):
                data_model.update(**updates)
        else:
            data_model.update(**updates)


# Override _data_sources on the generated DataModel with a typed List(Instance(ColumnDataSource))
# so Bokeh attaches every source to the Document and syncs in-place data updates.
DeckGL._data_model = type(
    f"{DeckGL._data_model.__name__}Sources",
    (DeckGL._data_model,),
    {
        "_data_sources": bp.List(bp.Instance(ColumnDataSource), default=[]),
        "_spec": bp.Dict(bp.String, bp.Any, default={}),
        "_layers": bp.List(bp.Dict(bp.String, bp.Any), default=[]),
        "_initial_view_state": bp.Dict(bp.String, bp.Any, default={}),
    },
)
