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
        pytest.param(
            "{project[code]}_{folder[name]}_{product[name]}",
            "dmo_sh010_plateMain_001",
            id="project_code",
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


@pytest.mark.parametrize(
    ("unnumbered", "existing", "expected"),
    [
        pytest.param(True, [], "sh010_plateMain", id="first_load_unnumbered"),
        pytest.param(
            True,
            ["sh010_plateMain"],
            "sh010_plateMain_001",
            id="second_load_starts_at_001",
        ),
        pytest.param(
            True,
            ["sh010_plateMain", "sh010_plateMain_001"],
            "sh010_plateMain_002",
            id="third_load",
        ),
        pytest.param(
            True,
            ["sh010_plateMain_001"],
            "sh010_plateMain",
            id="deleted_unnumbered_name_is_reused",
        ),
        pytest.param(
            True,
            ["sh010_plateMain_extra"],
            "sh010_plateMain",
            id="longer_name_does_not_take_it",
        ),
        pytest.param(False, [], "sh010_plateMain_001", id="setting_off"),
    ],
)
def test_unnumbered_first_item(monkeypatch, unnumbered, existing, expected):
    loader = make_loader(monkeypatch)
    monkeypatch.setattr(FileLoader, "unnumbered_first_item", unnumbered)
    stub = FakeStub(footages=existing)
    assert loader._get_loaded_item_name(stub, make_context()) == expected


@pytest.mark.parametrize(
    ("product_name", "current_name", "expected"),
    [
        pytest.param(
            "plateMain",
            "sh010_plateMain",
            "sh010_plateMain",
            id="unnumbered_name_kept",
        ),
        pytest.param(
            "plate_01",
            "sh010_plate_01",
            "sh010_plate_01",
            id="product_ending_in_digits_kept",
        ),
        pytest.param(
            "plateB",
            "sh010_plateMain",
            "sh010_plateB",
            id="switch_gets_unnumbered_name",
        ),
    ],
)
def test_update_with_unnumbered_first_item(
    monkeypatch, product_name, current_name, expected
):
    loader = make_loader(monkeypatch)
    monkeypatch.setattr(FileLoader, "unnumbered_first_item", True)
    stub = FakeStub(footages=[current_name])
    context = make_context(product_name=product_name)
    assert (
        loader._get_loaded_item_name(stub, context, current_name) == expected
    )
