import importlib.metadata
import json

import numpy as np
import pandas as pd
import pytest

try:
    import pydeck
except Exception:
    pydeck = None

pydeck_available = pytest.mark.skipif(pydeck is None, reason="requires pydeck")

from bokeh.core.serialization import Serializer
from panel.models.esm import ReactiveESM as _BkReactiveESM
from panel.pane import PaneBase, panel

from panel_deckgl import DeckGL


@pytest.fixture
def json_input():
    return (
        '{"initialViewState": {"bearing": -27.36, "latitude": 52.2323, '
        '"longitude": -1.415, "maxZoom": 15, "minZoom": 5, "pitch": 40.5, '
        '"zoom": 6}, "layers": [{"@@type": "HexagonLayer", "autoHighlight": '
        'true, "coverage": 1, "data": "https://raw.githubusercontent.com/'
        'uber-common/deck.gl-data/master/examples/3d-heatmap/heatmap-data.csv", '
        '"elevationRange": [0, 3000], "elevationScale": 50, "extruded": true, '
        '"getPosition": "@@=[lng, lat]", "id": "18a4e022-062c-428f-877f-c8c089472297", '
        '"pickable": true}], "mapStyle": "mapbox://styles/mapbox/dark-v9", '
        '"views": [{"@@type": "MapView", "controller": true}]}'
    )


@pytest.fixture
def mapbox_api_key():
    return (
        "pk.eyJ1IjoibWFyY3Nrb3ZtYWRzZW4iLCJhIjoiY2s1anMzcG5rMDYzazNvcm10NTFybTE4cSJ9."
        "TV1XBgaMfR-iTLvAXM_Iew"
    )


def test_entry_point_registered():
    eps = importlib.metadata.entry_points(group="panel.extensions")
    names = {ep.name: ep.value for ep in eps}
    assert names.get("deckgl") == "panel_deckgl"


def test_constructor_from_json(json_input, mapbox_api_key, document, comm):
    data = json.loads(json_input)
    expected_layers = data.pop("layers")
    expected_view_state = data.pop("initialViewState")

    pane = DeckGL(json_input, mapbox_api_key=mapbox_api_key, tooltips=True)
    model = pane.get_root(document, comm=comm)

    assert isinstance(model, _BkReactiveESM)
    assert model.data._spec == data
    assert model.data._layers == expected_layers
    assert model.data._initial_view_state == expected_view_state
    assert model.data.mapbox_api_key == mapbox_api_key
    assert model.data.tooltips is True

    pane._cleanup(model)
    assert pane._models == {}


@pydeck_available
def test_get_pydeck_pane_type_from_deck():
    deck = pydeck.Deck()
    pane_type = PaneBase.get_pane_type(deck)
    assert pane_type is DeckGL or pane_type.__name__ == "DeckGL"


@pydeck_available
def test_pydeck_pane_deck(document, comm):
    deck = pydeck.Deck(tooltip=True, api_keys={"mapbox": "ABC"})
    pane = DeckGL(deck)

    model = pane.get_root(document, comm=comm)
    assert isinstance(model, _BkReactiveESM)
    assert pane._models[model.ref["id"]][0] is model
    expected = {
        "mapProvider": "carto",
        "mapStyle": "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
        "views": [{"@@type": "MapView", "controller": True}],
    }
    if "tooltip" in model.data._spec:
        expected["tooltip"] = True
    assert model.data._spec == expected
    assert model.data.mapbox_api_key == deck.mapbox_key
    assert model.data.tooltips == deck._tooltip

    new_deck = pydeck.Deck(tooltip=False)
    pane.object = new_deck

    assert pane._models[model.ref["id"]][0] is model
    assert model.data.tooltips == new_deck._tooltip

    pane._cleanup(model)
    assert pane._models == {}


def test_duck_typed_pydeck_transform(document, comm):
    class FakeViewState:
        def __init__(self):
            self.latitude = 37.7749
            self.longitude = -122.4194
            self.zoom = 10
            self.min_zoom = None

        def to_json(self):
            return "{}"

    class FakeWidget:
        tooltip = {"text": "{name}"}
        configuration = "{}"

    class FakeDeck:
        def __init__(self):
            self.mapbox_key = "KEY123"
            self.deck_widget = FakeWidget()
            self.initial_view_state = FakeViewState()
            self.map_style = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"
            self.layers = [{"@@type": "ScatterplotLayer", "data": [{"x": 1, "y": 2}]}]
            self.views = [{"@@type": "MapView", "width": None, "height": None, "controller": True}]

    pane = DeckGL(None)
    pane.param.update(object=None)
    transformed = pane._transform_object(FakeDeck())
    assert transformed["mapbox_api_key"] == "KEY123"
    assert transformed["tooltip"] == {"text": "{name}"}
    assert transformed["configuration"] == "{}"
    assert transformed["data"]["initialViewState"] == {
        "latitude": 37.7749,
        "longitude": -122.4194,
        "zoom": 10,
    }
    assert transformed["data"]["views"] == [{"@@type": "MapView", "controller": True}]


def test_deckgl_empty_constructor(document, comm):
    pane = DeckGL()

    model = pane.get_root(document, comm)

    assert model.data._layers == []
    assert model.data._initial_view_state == {}
    assert model.data._spec == {}
    assert model.data._data_sources == []

    pane._cleanup(model)
    assert pane._models == {}


def test_deckgl_construct_layer(document, comm):
    pane = DeckGL({"layers": [{"data": [{"a": 1, "b": 2}, {"a": 3, "b": 7}]}]})

    model = pane.get_root(document, comm)

    assert model.data._layers == [{"data": 0}]
    assert len(model.data._data_sources) == 1
    data = model.data._data_sources[0].data
    assert np.array_equal(data["a"], np.array([1, 3]))
    assert np.array_equal(data["b"], np.array([2, 7]))


def test_deckgl_construct_dataframe_layer(document, comm):
    df = pd.DataFrame({"lng": [-122.4, -122.5], "lat": [37.7, 37.8]})
    pane = DeckGL({"layers": [{"@@type": "ScatterplotLayer", "data": df}]})

    model = pane.get_root(document, comm)

    assert model.data._layers == [{"@@type": "ScatterplotLayer", "data": 0}]
    assert len(model.data._data_sources) == 1
    data = model.data._data_sources[0].data
    assert np.array_equal(data["lng"], np.array([-122.4, -122.5]))
    assert np.array_equal(data["lat"], np.array([37.7, 37.8]))


def test_deckgl_update_layer(document, comm):
    layer = {"data": [{"a": 1, "b": 2}, {"a": 3, "b": 7}]}
    pane = DeckGL({"layers": [layer]})

    model = pane.get_root(document, comm)

    cds = model.data._data_sources[0]
    old_data = cds.data
    a_vals = cds.data["a"]
    layer["data"] = [{"a": 1, "b": 3}, {"a": 3, "b": 9}]
    pane.param.trigger("object")

    assert cds.data["a"] is a_vals
    assert cds.data is old_data
    assert np.array_equal(cds.data["b"], np.array([3, 9]))


def test_deckgl_update_layer_columns(document, comm):
    layer = {"data": [{"a": 1, "b": 2}, {"a": 3, "b": 7}]}
    pane = DeckGL({"layers": [layer]})

    model = pane.get_root(document, comm)

    cds = model.data._data_sources[0]
    old_data = cds.data
    layer["data"] = [{"c": 1, "b": 3}, {"c": 3, "b": 9}]
    pane.param.trigger("object")

    assert "a" not in cds.data
    assert cds.data is not old_data
    assert np.array_equal(cds.data["b"], np.array([3, 9]))
    assert np.array_equal(cds.data["c"], np.array([1, 3]))


def test_deckgl_append_layer(document, comm):
    layer = {"data": [{"a": 1, "b": 2}, {"a": 3, "b": 7}]}
    pane = DeckGL({"layers": [layer]})

    model = pane.get_root(document, comm)

    pane.object["layers"].append({"data": [{"c": 1, "b": 3}, {"c": 3, "b": 9}]})
    pane.param.trigger("object")

    assert len(model.data._layers) == 2
    assert len(model.data._data_sources) == 2
    cds1, cds2 = model.data._data_sources
    old_data = cds1.data
    a_vals, b_vals = old_data["a"], old_data["b"]
    layer1, layer2 = model.data._layers
    assert layer1["data"] == 0
    assert layer2["data"] == 1

    assert cds1.data is old_data
    assert cds1.data["a"] is a_vals
    assert cds1.data["b"] is b_vals
    assert np.array_equal(cds2.data["b"], np.array([3, 9]))
    assert np.array_equal(cds2.data["c"], np.array([1, 3]))


def test_deckgl_multiple_layers_keep_source_order(document, comm):
    first = {"id": "first", "data": [{"a": 1}, {"a": 2}]}
    second = {"id": "second", "data": [{"a": 3}, {"a": 4}]}
    pane = DeckGL({"layers": [first, second]})

    model = pane.get_root(document, comm)

    assert model.data._layers == [
        {"id": "first", "data": 0},
        {"id": "second", "data": 1},
    ]

    first["data"] = [{"a": 5}, {"a": 6}]
    second["data"] = [{"a": 7}, {"a": 8}]
    pane.param.trigger("object")

    assert np.array_equal(model.data._data_sources[0].data["a"], np.array([5, 6]))
    assert np.array_equal(model.data._data_sources[1].data["a"], np.array([7, 8]))


def test_deckgl_insert_layer(document, comm):
    layer = {"data": [{"a": 1, "b": 2}, {"a": 3, "b": 7}]}
    pane = DeckGL({"layers": [layer]})

    model = pane.get_root(document, comm)

    pane.object["layers"].insert(0, {"data": [{"c": 1, "b": 3}, {"c": 3, "b": 9}]})
    pane.param.trigger("object")

    assert len(model.data._layers) == 2
    assert len(model.data._data_sources) == 2
    cds1, cds2 = model.data._data_sources
    old_data = cds1.data
    a_vals, b_vals = old_data["a"], old_data["b"]
    layer1, layer2 = model.data._layers
    assert layer1["data"] == 1
    assert layer2["data"] == 0

    assert cds1.data is old_data
    assert cds1.data["a"] is a_vals
    assert cds1.data["b"] is b_vals
    assert np.array_equal(cds2.data["b"], np.array([3, 9]))
    assert np.array_equal(cds2.data["c"], np.array([1, 3]))


@pydeck_available
def test_pydeck_mapbox_api_key_issue_5790(document, comm):
    deck_wo_key = pydeck.Deck()
    pane_w_key = DeckGL(deck_wo_key, mapbox_api_key="ABC")

    model = pane_w_key.get_root(document, comm=comm)
    assert model.data.mapbox_api_key == "ABC"


@pydeck_available
def test_pydeck_no_min_max_zoom_issue_5790(document, comm):
    state_w_no_min_max_zoom = {
        "latitude": 37.7749,
        "longitude": -122.4194,
        "zoom": 10,
        "bearing": 0,
        "pitch": 0,
    }
    view_state = pydeck.ViewState(**state_w_no_min_max_zoom)
    deck = pydeck.Deck(initial_view_state=view_state)
    pane = DeckGL(deck)

    model = pane.get_root(document, comm=comm)
    assert model.data._initial_view_state == state_w_no_min_max_zoom


@pydeck_available
def test_pydeck_type_string_can_be_serialized_issue_5790(document, comm):
    serializer = Serializer(references=document.models.synced_references)
    data = [
        {
            "name": "24th St. Mission (24TH)",
            "code": "24",
            "address": "2800 Mission Street, San Francisco CA 94110",
            "entries": 12817,
            "exits": 12529,
        }
    ]

    layer = pydeck.Layer(
        "TextLayer",
        data,
        get_text_anchor=pydeck.types.String("middle"),
        get_alignment_baseline=pydeck.types.String("center"),
        size_units=pydeck.types.String("meters"),
    )
    deck = pydeck.Deck(layers=[layer])
    pane = DeckGL(deck)

    model = pane.get_root(document, comm=comm)
    serializer.serialize(model)
    assert Serializer._encoders.pop(pydeck.types.String)


@pytest.mark.parametrize(
    "paths",
    [
        [[[6.1, 46.1], [6.1, 46.2], [6.2, 46.2]]] * 4,
        [[[6.1, 46.1], [6.2, 46.2]], [[6.3, 46.3], [6.3, 46.4], [6.4, 46.4]]],
    ],
    ids=["equal-length", "ragged"],
)
def test_deckgl_nested_path_columns_keep_row_structure_issue_3953(document, comm, paths):
    records = [{"coordinates": path} for path in paths]
    pane = DeckGL({"layers": [{"@@type": "PathLayer", "data": records}]})

    model = pane.get_root(document, comm)

    column = model.data._data_sources[0].data["coordinates"]
    assert column.dtype == object
    assert column.shape == (len(paths),)
    for row, path in zip(column, paths):
        assert np.array_equal(row, path)


def test_deckgl_controls_jslink(document, comm):
    pane = DeckGL({"layers": []})
    controls = pane.controls(jslink=True)
    model = controls.get_root(document, comm=comm)
    assert model is not None
    assert panel(pane) is pane
