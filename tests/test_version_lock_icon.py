"""The icon that shows a version lock on loaded items."""

import json

import pytest
from fakes import FakeStub, make_context
from test_loader_update_name import (
    update_background_loader,
    update_file_loader,
)

from ayon_aftereffects.api import lib, pipeline
from ayon_aftereffects.api.ws_stub import AfterEffectsServerStub
from ayon_aftereffects.plugins.inventory import lock_version


class FakeProject:
    """After Effects behind the websocket: items, names and metadata."""

    def __init__(self, items, metadata):
        self.items = {item["id"]: item for item in items}
        self.metadata = metadata
        self.renamed = []

    def call_on_client(self, _client, route, **kwargs):
        return getattr(self, route.removeprefix("AfterEffects."))(**kwargs)

    def get_metadata(self):
        return json.dumps(self.metadata)

    def get_items(self, **_kwargs):
        return json.dumps(list(self.items.values()))

    def imprint(self, payload):
        self.metadata = json.loads(payload)

    def rename_item(self, item_id, item_name):
        self.items[item_id]["name"] = item_name
        self.renamed.append(item_id)

    def name(self, item_id):
        return self.items[item_id]["name"]


def footage(item_id, name, path="/plate.exr"):
    return {"id": item_id, "name": name, "type": "footage", "path": path}


def container(*members, **data):
    return {
        "id": "ayon.load.container",
        "name": "plateMain",
        "namespace": "plateMain_001",
        "loader": "FileLoader",
        "representation": "repre-id",
        "members": list(members),
        **data,
    }


@pytest.fixture
def open_project(monkeypatch):
    def _open(items, metadata):
        project = FakeProject(items, metadata)
        stub = AfterEffectsServerStub.__new__(AfterEffectsServerStub)
        stub.websocketserver = project
        for module in (lib, pipeline, lock_version):
            monkeypatch.setattr(module, "get_stub", lambda: stub)
        return project

    return _open


@pytest.mark.parametrize(
    ("name", "locked", "expected"),
    [
        pytest.param("▼plate", True, "🔒plate", id="lock"),
        pytest.param("🔒plate", True, "🔒plate", id="already_marked"),
        pytest.param("my plate", True, "🔒my plate", id="lock_renamed"),
        pytest.param("🔒plate", False, "▼plate", id="unlock"),
        pytest.param("▼plate", False, "▼plate", id="never_locked"),
        pytest.param("my plate", False, "my plate", id="renamed_unlocked"),
        pytest.param("▼a🔒b▼c", True, "🔒a🔒b▼c", id="icons_inside_are_kept"),
        pytest.param("▼🔒ref", True, "🔒🔒ref", id="lock_own_padlock"),
        pytest.param("🔒🔒ref", False, "▼🔒ref", id="unlock_own_padlock"),
        pytest.param("🔒▼ref", False, "▼▼ref", id="unlock_own_arrow"),
    ],
)
def test_name_for_lock_state(name, locked, expected):
    assert lib.get_version_lock_name(name, locked) == expected


def test_lock_and_unlock_actions(open_project):
    project = open_project(
        [footage(1, "▼plate_001"), footage(2, "▼matte_001")],
        [container(1), container(2)],
    )
    lock_version.LockVersions().process([next(iter(pipeline.ls()))])
    assert (project.name(1), project.name(2)) == ("🔒plate_001", "▼matte_001")
    assert project.metadata[0]["version_locked"] is True

    lock_version.UnlockVersions().process([next(iter(pipeline.ls()))])
    assert project.name(1) == "▼plate_001"
    assert project.metadata[0]["version_locked"] is False


def test_inventory_name_has_no_lock_icon(open_project):
    open_project(
        [footage(1, "🔒plate_001")], [container(1, version_locked=True)]
    )
    assert [item["objectName"] for item in pipeline.ls()] == ["plate_001"]


@pytest.mark.parametrize(
    ("items", "metadata", "expected"),
    [
        pytest.param(
            [footage(1, "▼plate")],
            [container(1, version_locked=True)],
            {1: "🔒plate"},
            id="locked_before_the_icon_existed",
        ),
        pytest.param(
            [footage(1, "🔒plate")],
            [container(1, version_locked=False)],
            {1: "▼plate"},
            id="unlocked_but_still_marked",
        ),
        pytest.param(
            [footage(1, "🔒plate_001"), footage(2, "🔒plate_002")],
            [container(1, version_locked=True)],
            {2: "▼plate_002"},
            id="duplicate_is_not_locked",
        ),
        pytest.param(
            [
                {"id": 1, "name": "▼bg", "type": "folder", "path": ""},
                {"id": 2, "name": "▼bg", "type": "comp", "path": ""},
                footage(3, "sky"),
            ],
            [container(1, 2, 3, version_locked=True)],
            {1: "🔒bg", 2: "🔒bg"},
            id="background_marks_folder_and_comp_only",
        ),
        pytest.param(
            [
                {"id": 1, "name": "🔒 COMPS", "type": "folder", "path": ""},
                footage(2, "🔒 solid", path=""),
            ],
            [],
            {},
            id="artist_items_are_left_alone",
        ),
        pytest.param(
            [{"id": 1, "name": "renderMain", "type": "comp", "path": ""}],
            [
                container(1, version_locked=True),
                {"id": "ayon.create.instance", "members": [1]},
            ],
            {},
            id="publish_instance_keeps_product_name",
        ),
        pytest.param(
            [footage(1, "▼plate")],
            [{"id": "publish_context"}, container(1)],
            {},
            id="nothing_to_fix",
        ),
    ],
)
def test_repair_on_workfile_open(
    monkeypatch, open_project, items, metadata, expected
):
    project = open_project(items, metadata)
    monkeypatch.setattr(pipeline, "run_scripts", lambda auto: None)
    pipeline.on_workfile_opened()
    assert {i: project.name(i) for i in project.renamed} == expected


def test_failed_repair_does_not_stop_scripts(monkeypatch):
    def fail():
        raise ValueError("After Effects said no")

    ran = []
    monkeypatch.setattr(pipeline, "sync_version_lock_icons", fail)
    monkeypatch.setattr(pipeline, "run_scripts", lambda auto: ran.append(auto))
    pipeline.on_workfile_opened()
    assert ran == [True]


@pytest.mark.parametrize(
    "update", [update_file_loader, update_background_loader]
)
@pytest.mark.parametrize(
    ("lock_data", "expected"),
    [
        pytest.param({"version_locked": True}, "🔒sh010_plate_001", id="on"),
        pytest.param({"version_locked": False}, "▼sh010_plate_001", id="off"),
        pytest.param({}, "▼sh010_plate_001", id="never_locked"),
    ],
)
def test_update_keeps_lock_icon(monkeypatch, update, lock_data, expected):
    stub = FakeStub()
    context = make_context("sh010", "plate")
    update(monkeypatch, stub, "sh010_plate_001", context, **lock_data)
    assert stub.written_name == expected


@pytest.mark.parametrize(
    "update", [update_file_loader, update_background_loader]
)
def test_locked_item_name_is_taken(monkeypatch, update):
    stub = FakeStub()
    for kind in ("footages", "comps"):
        stub.items_by_kind[kind] = stub._make_items(["sh010_plate_001"])
        stub.items_by_kind[kind][0].name = "🔒sh010_plate_001"
    context = make_context("sh010", "plate")
    update(monkeypatch, stub, "sh010_matte_001", context)
    assert stub.written_name == "▼sh010_plate_002"
