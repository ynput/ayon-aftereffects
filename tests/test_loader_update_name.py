"""Names the loaders give an item when its container is updated."""

from types import SimpleNamespace

import pytest
from fakes import ICON, FakeStub, make_context

from ayon_aftereffects.plugins.load import load_background, load_file


def update_file_loader(
    monkeypatch, stub, namespace, context, **container_data
):
    monkeypatch.setattr(
        load_file.FileLoader, "get_stub", staticmethod(lambda: stub)
    )
    loader = load_file.FileLoader()
    monkeypatch.setattr(loader, "filepath_from_context", lambda _: "/a.exr")
    container = {
        "layer": SimpleNamespace(id=0),
        "namespace": namespace,
        **container_data,
    }
    loader.update(container, context)


def update_background_loader(
    monkeypatch, stub, namespace, context, **container_data
):
    loader_cls = load_background.BackgroundLoader
    monkeypatch.setattr(loader_cls, "get_stub", staticmethod(lambda: stub))
    monkeypatch.setattr(load_background, "get_background_layers", lambda _: [])
    loader = loader_cls()
    monkeypatch.setattr(loader, "filepath_from_context", lambda _: "/bg.json")
    container = {
        "layer": SimpleNamespace(id=0),
        "namespace": namespace,
        "members": [0, 0],
        **container_data,
    }
    loader.update(container, context)


@pytest.mark.parametrize(
    "update", [update_file_loader, update_background_loader]
)
@pytest.mark.parametrize(
    ("namespace", "folder", "product", "existing", "expected"),
    [
        pytest.param(
            "sh010_plate_002",
            "sh010",
            "plate",
            ["sh010_plate_002"],
            "sh010_plate_002",
            id="version_change_keeps_name",
        ),
        pytest.param(
            "sh010_plate_1000",
            "sh010",
            "plate",
            ["sh010_plate_1000"],
            "sh010_plate_1000",
            id="version_change_keeps_four_digit_name",
        ),
        pytest.param(
            "sh010_plate_001",
            "sh010",
            "matte",
            ["sh010_plate_001", "sh010_matte_001"],
            "sh010_matte_002",
            id="product_switch_gets_next_free_name",
        ),
        pytest.param(
            "sh010_plate_001",
            "sh020",
            "plate",
            ["sh010_plate_001"],
            "sh020_plate_001",
            id="folder_switch_gets_new_name",
        ),
    ],
)
def test_update_name(
    monkeypatch, update, namespace, folder, product, existing, expected
):
    stub = FakeStub(footages=existing, comps=existing)
    update(monkeypatch, stub, namespace, make_context(folder, product))
    assert stub.written_name == f"{ICON}{expected}"


@pytest.mark.parametrize(
    "update", [update_file_loader, update_background_loader]
)
@pytest.mark.parametrize(
    ("version", "existing", "expected"),
    [
        pytest.param(
            4,
            ["sh010_plateMain_v003_001"],
            "sh010_plateMain_v004_001",
            id="version_change_renames_item",
        ),
        pytest.param(
            4,
            ["sh010_plateMain_v003_001", "sh010_plateMain_v004_001"],
            "sh010_plateMain_v004_002",
            id="version_already_loaded_gets_next_number",
        ),
        pytest.param(
            3,
            ["sh010_plateMain_v003_001"],
            "sh010_plateMain_v003_001",
            id="same_version_keeps_name",
        ),
    ],
)
def test_update_name_with_version_in_template(
    monkeypatch, update, version, existing, expected
):
    for loader_cls in (
        load_file.FileLoader,
        load_background.BackgroundLoader,
    ):
        monkeypatch.setattr(
            loader_cls,
            "loaded_item_name_template",
            "{folder[name]}_{product[name]}_{version[name]}",
        )
    stub = FakeStub(footages=existing, comps=existing)
    context = make_context(version=version)
    update(monkeypatch, stub, "sh010_plateMain_v003_001", context)
    assert stub.written_name == f"{ICON}{expected}"
