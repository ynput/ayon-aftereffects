"""Output paths of comps the artist queued by hand."""

from types import SimpleNamespace

import pyblish.api
import pytest

from ayon_aftereffects.plugins.create import create_render
from ayon_aftereffects.plugins.publish import validate_render_queue


class FakeSyncStub:
    """An After Effects project where every comp is already queued."""

    def __init__(self, comps, queue_error=None):
        self.comps = [
            SimpleNamespace(id=comp_id, name=name) for comp_id, name in comps
        ]
        self.queue_error = queue_error
        self.completed = []

    def get_render_queue_comps(self):
        return self.comps

    def add_comp_to_render_queue(self, comp_id):
        if self.queue_error:
            raise self.queue_error
        self.completed.append(comp_id)
        return True


@pytest.fixture
def make_creator(monkeypatch):
    def _make(stub):
        monkeypatch.setattr(create_render.api, "get_stub", lambda: stub)
        creator = create_render.RenderCreator.__new__(
            create_render.RenderCreator
        )
        creator.create_context = SimpleNamespace(
            host_name="aftereffects",
            get_current_project_name=lambda: "demo",
            get_current_project_entity=lambda: {"name": "demo"},
            get_current_folder_entity=lambda: {"path": "/shots/sh010"},
            get_current_task_entity=lambda: {"name": "comp"},
        )
        creator.added = []
        creator._add_new_instance = (
            lambda name, data: creator.added.append(data["members"][0])
        )
        creator.get_product_type_items = list
        creator.get_product_name = lambda **_kwargs: "renderMain"
        return creator

    return _make


def make_instance(render_target):
    return SimpleNamespace(creator_attributes={"render_target": render_target})


@pytest.mark.parametrize(
    ("render_target", "completed"),
    [
        pytest.param("local", [1, 2], id="local"),
        pytest.param("farm", [1, 2], id="farm"),
        # Only the artist knows the folder of the existing frames
        pytest.param("frames", [2], id="existing_frames"),
    ],
)
def test_sync_completes_queue_items(make_creator, render_target, completed):
    stub = FakeSyncStub([(1, "known"), (2, "new")])
    creator = make_creator(stub)
    creator._sync_with_render_queue({1: make_instance(render_target)})
    assert creator.added == [2]
    assert stub.completed == completed


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(ValueError("After Effects error"), id="host_error"),
        pytest.param(ConnectionError("gone"), id="disconnected"),
    ],
)
def test_sync_survives_queue_item_it_cannot_complete(make_creator, error):
    stub = FakeSyncStub([(1, "known"), (2, "a"), (3, "b")], queue_error=error)
    creator = make_creator(stub)
    creator._sync_with_render_queue({1: make_instance("local")})
    assert creator.added == [2, 3]


class FakeRepairStub:
    """One queued comp whose item may have no Output To."""

    def __init__(self, can_complete=True):
        self.has_output = False
        self.can_complete = can_complete

    def add_comp_to_render_queue(self, comp_id):
        self.has_output = self.can_complete
        return True

    def get_render_info(self, comp_id):
        if not self.has_output:
            raise ValueError("Output To is not set")
        return [object()]


def repair_queue(monkeypatch, stub, render_target):
    monkeypatch.setattr(validate_render_queue, "get_stub", lambda: stub)
    instance = pyblish.api.Context().create_instance(
        "renderMain",
        comp_id=7,
        comp_name="SH010",
        render_queue_item_count=1,
        creator_attributes={"render_target": render_target},
    )
    validate_render_queue.ValidateRenderQueue.repair(instance)


@pytest.mark.parametrize("render_target", ["local", "farm"])
def test_queue_repair_sets_missing_output(monkeypatch, render_target):
    stub = FakeRepairStub()
    repair_queue(monkeypatch, stub, render_target)
    assert stub.has_output


def test_queue_repair_fails_when_item_stays_broken(monkeypatch):
    with pytest.raises(ValueError, match="Output To is not set"):
        repair_queue(monkeypatch, FakeRepairStub(can_complete=False), "local")


def test_queue_repair_never_guesses_folder_of_existing_frames(monkeypatch):
    stub = FakeRepairStub()
    with pytest.raises(validate_render_queue.PublishError):
        repair_queue(monkeypatch, stub, "frames")
    assert not stub.has_output
