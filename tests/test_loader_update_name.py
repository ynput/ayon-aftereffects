"""Names the loaders give an item when its container is updated."""

from types import SimpleNamespace

import pytest

from ayon_aftereffects.api.ws_stub import AfterEffectsServerStub
from ayon_aftereffects.plugins.load import load_background, load_file

ICON = AfterEffectsServerStub.LOADED_ICON


class FakeStub:
    """Records the name each loader writes back to After Effects."""

    LOADED_ICON = ICON

    def __init__(self, item_names):
        self.items = [
            SimpleNamespace(id=index, name=f"{ICON}{name}")
            for index, name in enumerate(item_names)
        ]
        self.written_name = None

    def get_items(self, comps, folders=False, footages=False):
        return self.items

    def replace_item(self, item_id, path, item_name):
        self.written_name = item_name

    def reload_background(self, comp_id, item_name, layers):
        self.written_name = item_name
        return SimpleNamespace(id=comp_id, members=[comp_id])

    def imprint(self, item_id, data, all_items=None, items_meta=None):
        pass


def make_context(folder_name, product_name):
    return {
        "project": {"name": "test"},
        "folder": {"name": folder_name},
        "product": {"name": product_name},
        "representation": {"id": "repre-id"},
    }


def update_file_loader(monkeypatch, stub, namespace, context):
    monkeypatch.setattr(
        load_file.FileLoader, "get_stub", staticmethod(lambda: stub)
    )
    loader = load_file.FileLoader()
    monkeypatch.setattr(loader, "filepath_from_context", lambda _: "/a.exr")
    container = {"layer": SimpleNamespace(id=0), "namespace": namespace}
    loader.update(container, context)


def update_background_loader(monkeypatch, stub, namespace, context):
    loader_cls = load_background.BackgroundLoader
    monkeypatch.setattr(loader_cls, "get_stub", staticmethod(lambda: stub))
    monkeypatch.setattr(
        load_background, "get_representation_path", lambda _: "/bg.json"
    )
    monkeypatch.setattr(load_background, "get_background_layers", lambda _: [])
    container = {
        "layer": SimpleNamespace(id=0),
        "namespace": namespace,
        "members": [0, 0],
    }
    loader_cls().update(container, context)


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
    stub = FakeStub(existing)
    update(monkeypatch, stub, namespace, make_context(folder, product))
    assert stub.written_name == f"{ICON}{expected}"
