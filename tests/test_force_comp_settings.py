"""Which composition settings AYON forces, on create and on Repair."""

from types import SimpleNamespace

import pyblish.api
import pytest

from ayon_aftereffects.api import lib
from ayon_aftereffects.plugins.create import create_render
from ayon_aftereffects.plugins.publish import validate_scene_settings

FRAMES = (1001, 10, 24)
NO_FRAMES = (None, None, None)
RESOLUTION = (2048, 858)
NO_RESOLUTION = (None, None)


def entity(width):
    return {
        "attrib": {
            "frameStart": 1001,
            "frameEnd": 1010,
            "handleStart": 0,
            "handleEnd": 0,
            "fps": 24,
            "resolutionWidth": width,
            "resolutionHeight": 858,
        }
    }


class FakeStub:
    """One selected comp, recording the properties AYON sets on it."""

    def __init__(self):
        self.comp_properties = []

    def get_active_document_full_name(self):
        return "/proj/sh010_v001.aep"

    def get_selected_items(self, comps, folders, footages):
        return [SimpleNamespace(id=7, name="SH010")]

    def set_comp_properties(self, comp_id, *properties):
        self.comp_properties.append((comp_id, *properties))

    def add_comp_to_render_queue(self, comp_id):
        return True

    def print_msg(self, message):
        pass


@pytest.fixture
def stub(monkeypatch):
    fake = FakeStub()
    monkeypatch.setattr(create_render.api, "get_stub", lambda: fake)
    monkeypatch.setattr(lib, "get_stub", lambda: fake)
    # The current context can be another shot than the instance's
    monkeypatch.setattr(lib, "get_current_task_entity", lambda: entity(1))
    return fake


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        pytest.param({}, [(7, *FRAMES, *NO_RESOLUTION)], id="defaults"),
        pytest.param(
            {"force_setting_values": True, "force_resolution": True},
            [(7, *FRAMES, *RESOLUTION)],
            id="both",
        ),
        pytest.param(
            {"force_setting_values": False, "force_resolution": True},
            [(7, *NO_FRAMES, *RESOLUTION)],
            id="only_resolution",
        ),
        pytest.param(
            {"force_setting_values": False, "force_resolution": False},
            [],
            id="neither",
        ),
    ],
)
def test_create_forces_only_what_is_enabled(stub, settings, expected):
    creator = create_render.RenderCreator.__new__(create_render.RenderCreator)
    creator.create_context = SimpleNamespace(
        get_task_entity=lambda folder_path, task_name: entity(2048)
    )
    creator.rename_comp_to_product_name = False
    creator._add_new_instance = lambda name, data: None
    for key, value in settings.items():
        setattr(creator, key, value)

    creator.create(
        "renderMain",
        {"folderPath": "/shots/sh010", "task": "comp"},
        {
            "use_selection": True,
            "render_target": "local",
            "mark_for_review": True,
        },
    )

    assert stub.comp_properties == expected


@pytest.mark.parametrize(
    ("skip_resolution", "size"),
    [
        pytest.param([".*"], NO_RESOLUTION, id="resolution_skipped"),
        pytest.param(["anim"], RESOLUTION, id="other_task_skipped"),
        pytest.param([], RESOLUTION, id="resolution_validated"),
    ],
)
@pytest.mark.parametrize(
    "entities",
    [
        pytest.param(
            {"taskEntity": entity(2048), "folderEntity": entity(999)},
            id="task",
        ),
        pytest.param(
            {"taskEntity": None, "folderEntity": entity(2048)}, id="folder"
        ),
    ],
)
def test_scene_settings_repair(
    monkeypatch, tmp_path, stub, skip_resolution, size, entities
):
    plugin = validate_scene_settings.ValidateSceneSettings
    monkeypatch.setattr(plugin, "skip_resolution_check", skip_resolution)
    workfile = tmp_path / "sh010.aep"
    workfile.touch()
    instance = pyblish.api.Context().create_instance(
        "renderMain", source=str(workfile), comp_id=7, task="comp", **entities
    )

    plugin.repair(instance)

    # Duration is validated even when timelines are skipped
    assert stub.comp_properties == [(7, *FRAMES, *size)]
