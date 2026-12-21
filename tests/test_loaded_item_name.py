"""Names the loaders give a new item, from the name template setting."""

import pytest
from fakes import FakeStub, make_context

from ayon_core.pipeline.load import LoadError

from ayon_aftereffects.plugins.load.load_background import BackgroundLoader
from ayon_aftereffects.plugins.load.load_file import FileLoader


def make_loader(monkeypatch, template=None, loader_cls=FileLoader):
    # 'None' keeps the class default template.
    if template is not None:
        monkeypatch.setattr(loader_cls, "loaded_item_name_template", template)
    return loader_cls()


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        pytest.param(None, "sh010_plateMain_001", id="default"),
        pytest.param("{product[name]}", "plateMain_001", id="product_only"),
        pytest.param(
            "{project[name]}_{folder[type]}_{product[type]}"
            "_{representation[name]}",
            "demo_Shot_plate_exr_001",
            id="every_other_key",
        ),
        pytest.param(
            "{product[name]}_{version[name]}",
            "plateMain_v003_001",
            id="version_name",
        ),
        pytest.param(
            "{product[name]}_{version[version]}",
            "plateMain_v003_001",
            id="version_number_padded",
        ),
    ],
)
def test_new_item_name(monkeypatch, template, expected):
    loader = make_loader(monkeypatch, template)
    assert loader._get_loaded_item_name(FakeStub(), make_context()) == (
        expected
    )


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        pytest.param("{version[name]}", "HERO_001", id="hero_name"),
        pytest.param("{version[version]}", "hero_001", id="hero_number"),
    ],
)
def test_hero_version(monkeypatch, template, expected):
    loader = make_loader(monkeypatch, template)
    assert (
        loader._get_loaded_item_name(FakeStub(), make_context(version=-3))
        == expected
    )


def test_context_is_not_changed(monkeypatch):
    loader = make_loader(monkeypatch, "{version[version]}")
    context = make_context()
    loader._get_loaded_item_name(FakeStub(), context)
    assert context == make_context()


def test_unknown_key_names_the_setting(monkeypatch):
    loader = make_loader(monkeypatch, "{task[name]}")
    with pytest.raises(LoadError) as error:
        loader._get_loaded_item_name(FakeStub(), make_context())
    message = str(error.value)
    assert "aftereffects/load/FileLoader/loaded_item_name_template" in message
    assert "task[name]" in message


def test_loaded_icon_is_ignored_when_comparing_names(monkeypatch):
    loader = make_loader(monkeypatch)
    stub = FakeStub(footages=["sh010_plateMain_001", "sh010_plateMain_002"])
    assert loader._get_loaded_item_name(stub, make_context()) == (
        "sh010_plateMain_003"
    )


@pytest.mark.parametrize(
    ("loader_cls", "expected"),
    [
        pytest.param(FileLoader, "sh010_plateMain_002", id="file_footages"),
        pytest.param(
            BackgroundLoader, "sh010_plateMain_003", id="background_comps"
        ),
    ],
)
def test_each_loader_compares_its_own_kind_of_item(
    monkeypatch, loader_cls, expected
):
    loader = make_loader(monkeypatch, loader_cls=loader_cls)
    stub = FakeStub(
        footages=["sh010_plateMain_001"],
        comps=["sh010_plateMain_001", "sh010_plateMain_002"],
    )
    assert loader._get_loaded_item_name(stub, make_context()) == expected


@pytest.mark.parametrize(
    ("current_name", "expected"),
    [
        pytest.param("plateMain_004", "plateMain_004", id="same_name_kept"),
        pytest.param(
            "sh010_plateMain_004",
            "plateMain_002",
            id="name_from_old_template_is_renamed",
        ),
    ],
)
def test_update_with_custom_template(monkeypatch, current_name, expected):
    loader = make_loader(monkeypatch, "{product[name]}")
    stub = FakeStub(footages=["plateMain_001", current_name])
    assert (
        loader._get_loaded_item_name(stub, make_context(), current_name)
        == expected
    )
