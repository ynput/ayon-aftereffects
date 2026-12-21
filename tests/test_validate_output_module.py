"""Tests for the Output Module profile flow.

`RenderCreator` stores the Create Render 'Output Module profiles' in the
instance transient data and `ValidateOutputModule` validates against the
profile matching the instance context.

AYON, pyblish and After Effects are not available here, so the plugins are
loaded by path with small stand-in modules. The settings models need
`ayon_server`, so they are checked through their source.

Run with pytest, or directly::

    python tests/test_validate_output_module.py
"""

from __future__ import annotations

import ast
import sys
import types

try:
    from tests._helpers import EXR, MP4, ROOT, load_api_module, run
except ImportError:  # run directly as a script
    from _helpers import EXR, MP4, ROOT, load_api_module, run


class _PublishXmlValidationError(Exception):
    def __init__(self, plugin, message, key=None, formatting_data=None):
        super().__init__(message)
        self.key = key
        self.formatting_data = formatting_data or {}


class _CreatorError(Exception):
    pass


class _OptionalMixin:
    def is_active(self, data):
        return True


class _CreatedInstance:
    def __init__(self, product_base_type=None, product_type=None,
                 product_name=None, data=None, creator=None):
        self.data = dict(data or {})
        self.data["productName"] = product_name
        self.id = "instance-id"
        self.transient_data = {}

    @classmethod
    def from_existing(cls, data, creator):
        return cls(data=data, product_name=data.get("productName"))

    def get(self, key, default=None):
        return self.data.get(key, default)

    def data_to_store(self):
        return dict(self.data)


def _filter_profiles(profiles, criteria, logger=None):
    """Small stand-in of `ayon_core.lib.filter_profiles`.

    Empty filters match anything, the profile with most matching
    filters wins.
    """
    best = None
    best_score = -1
    for profile in profiles:
        score = 0
        for key, value in criteria.items():
            allowed = profile.get(key) or []
            if not allowed:
                continue
            if value not in allowed:
                break
            score += 1
        else:
            if score > best_score:
                best, best_score = profile, score
    return best


class _Log:
    def __init__(self):
        self.messages = []

    def _add(self, msg, *args, **_kwargs):
        self.messages.append(msg % args if args else msg)

    debug = info = warning = error = _add


class _Stub:
    def __init__(self, modules=None):
        self.modules = modules or []
        self.writes = []
        self.imprinted = []
        self.applied = []

    def get_output_module_info(self, comp_id):
        return self.modules

    def apply_output_module(self, comp_id, index, extension="", codec=""):
        self.applied.append((comp_id, index, extension))
        return {"index": index, "extension": extension, "error": ""}

    def fix_output_module(self, comp_id, index, file_name, **_kwargs):
        self.writes.append((comp_id, index, file_name))
        return {"file_name": file_name}

    def imprint(self, instance_id, data):
        self.imprinted.append(instance_id)


STUB = _Stub()


def _install_stand_ins():
    """Register stand-in modules for the plugin imports."""
    def module(name, **attrs):
        mod = types.ModuleType(name)
        mod.__dict__.update(attrs)
        sys.modules[name] = mod
        return mod

    pyblish = module("pyblish")
    pyblish.api = module(
        "pyblish.api",
        InstancePlugin=object,
        ValidatorOrder=1,
    )
    module(
        "ayon_core.lib",
        filter_profiles=_filter_profiles,
        prepare_template_data=lambda data: data,
        BoolDef=object,
        EnumDef=object,
        UISeparatorDef=object,
        MaterialSymbolsIcon=lambda *args, **kwargs: None,
    )
    module(
        "ayon_core.pipeline",
        OptionalPyblishPluginMixin=_OptionalMixin,
        PublishXmlValidationError=_PublishXmlValidationError,
        Creator=object,
        CreatedInstance=_CreatedInstance,
        CreatorError=_CreatorError,
    )
    module("ayon_core.pipeline.create", PRODUCT_NAME_ALLOWED_SYMBOLS="\\w")
    module("ayon_core.pipeline.publish", RepairAction=object)
    module("ayon_core")

    api = module("ayon_aftereffects.api", get_stub=lambda: STUB)
    module("ayon_aftereffects", api=api)
    api.output_module = load_api_module(
        "ayon_aftereffects.api.output_module", "output_module.py"
    )

    class _NotConnected(Exception):
        pass

    module(
        "ayon_aftereffects.api.ws_stub",
        ConnectionNotEstablishedYet=_NotConnected,
    )
    module("ayon_aftereffects.api.pipeline", cache_and_get_instances=None)
    module("ayon_aftereffects.api.lib", set_settings=None)


def _load_plugin(spec_name, *parts):
    import importlib.util

    path = ROOT.joinpath("client", "ayon_aftereffects", "plugins", *parts)
    spec = importlib.util.spec_from_file_location(spec_name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_install_stand_ins()
validate_mod = _load_plugin(
    "validate_output_module", "publish", "validate_output_module.py"
)
create_mod = _load_plugin("create_render", "create", "create_render.py")
ValidateOutputModule = validate_mod.ValidateOutputModule
ValidateOutputModule.log = _Log()
RenderCreator = create_mod.RenderCreator

COMP_PROFILE = {
    "name": "Comp EXR",
    "folder_types": [],
    "task_types": ["Compositing"],
    "output": EXR,
}
DEFAULT_PROFILE = {
    "name": "Default MP4",
    "folder_types": [],
    "task_types": [],
    "output": MP4,
}


class _Instance:
    def __init__(self, data):
        self.data = data


def _instance(profile, with_transient=True):
    data = {
        "productName": "renderMain",
        "comp_id": 1,
        "comp_name": "renderMain",
        "render_queue_file_paths": ["renderMain_[#####].exr"],
    }
    if with_transient:
        data["transientData"] = {"output_module_profile": profile}
    return _Instance(data)


def _module(file_name, fmt="OpenEXR"):
    return {"index": 1, "file_name": file_name, "format": fmt, "codec": ""}


# --- ValidateOutputModule ---------------------------------------------------

def test_no_transient_data_skips_validation():
    instance = _instance(None, with_transient=False)
    assert ValidateOutputModule._get_presets(instance) == []


def test_no_matching_profile_skips_validation():
    STUB.modules = [_module("wrong.mov", "QuickTime")]
    # The creator stores an empty dict when no profile matches
    instance = _instance({})
    assert ValidateOutputModule._get_presets(instance) == []
    ValidateOutputModule().process(instance)


def test_profile_output_is_the_expected_preset():
    presets = ValidateOutputModule._get_presets(_instance(COMP_PROFILE))
    assert [p["format"] for p in presets] == ["OpenEXR"]


def test_empty_output_label_falls_back_to_profile_name():
    profile = dict(COMP_PROFILE, output=dict(EXR, label=""))
    presets = ValidateOutputModule._get_presets(_instance(profile))
    assert presets[0]["label"] == "Comp EXR"


def test_matching_output_module_passes():
    STUB.modules = [_module("renderMain_[#####].exr")]
    ValidateOutputModule().process(_instance(COMP_PROFILE))


def test_wrong_format_fails_with_profile_label():
    STUB.modules = [_module("renderMain.mov", "QuickTime")]
    try:
        ValidateOutputModule().process(_instance(COMP_PROFILE))
    except _PublishXmlValidationError as exc:
        assert exc.key == "not_allowed", exc.key
        assert "openexr sequence" in exc.formatting_data["allowed"].lower()
    else:
        raise AssertionError("Wrong format was not reported")


def test_wrong_name_fails():
    STUB.modules = [_module("comp_v001_[#####].exr")]
    try:
        ValidateOutputModule().process(_instance(COMP_PROFILE))
    except _PublishXmlValidationError as exc:
        assert exc.key == "name", exc.key
    else:
        raise AssertionError("Wrong name was not reported")


def test_repair_uses_transient_profile():
    STUB.modules = [_module("comp_v001_[#####].exr")]
    STUB.writes = []
    ValidateOutputModule.repair(_instance(COMP_PROFILE))
    assert STUB.writes == [(1, 1, "renderMain_[#####].exr")], STUB.writes


def test_repair_without_profile_writes_nothing():
    STUB.modules = [_module("comp_v001_[#####].exr")]
    STUB.writes = []
    ValidateOutputModule.repair(_instance(None, with_transient=False))
    assert STUB.writes == []


def test_validator_has_no_preset_settings():
    assert not hasattr(ValidateOutputModule, "presets")
    assert not hasattr(ValidateOutputModule, "check_format")


# --- RenderCreator ----------------------------------------------------------

class _CreateContext:
    """Folder '/shot' is a Shot with tasks 'comp' and 'anim'."""

    TASK_TYPES = {"comp": "Compositing", "anim": "Animation"}

    def get_folder_entity(self, folder_path):
        return {"path": folder_path, "folderType": "Shot"}

    def get_task_entity(self, folder_path, task_name):
        return {"name": task_name, "taskType": self.TASK_TYPES[task_name]}


class _Changes:
    def __init__(self, *keys):
        self.changed_keys = set(keys)

    def get(self, key):
        return None


def _creator(profiles):
    creator = RenderCreator.__new__(RenderCreator)
    creator.output_module_profiles = profiles
    creator.create_context = _CreateContext()
    creator.log = _Log()
    creator.rename_comp_to_product_name = False
    creator.added = []
    creator._add_instance_to_context = creator.added.append
    return creator


def _profile_of(instance):
    return instance.transient_data["output_module_profile"]


def test_creator_stores_most_specific_profile():
    creator = _creator([DEFAULT_PROFILE, COMP_PROFILE])
    creator._add_new_instance(
        "renderMain", {"folderPath": "/shot", "task": "comp"}
    )
    assert _profile_of(creator.added[0]) == COMP_PROFILE


def test_creator_stores_generic_profile_for_other_tasks():
    creator = _creator([DEFAULT_PROFILE, COMP_PROFILE])
    creator._add_new_instance(
        "renderMain", {"folderPath": "/shot", "task": "anim"}
    )
    assert _profile_of(creator.added[0]) == DEFAULT_PROFILE


def test_creator_without_task_uses_generic_profile():
    creator = _creator([DEFAULT_PROFILE, COMP_PROFILE])
    creator._add_new_instance("renderMain", {"folderPath": "/shot"})
    assert _profile_of(creator.added[0]) == DEFAULT_PROFILE


def test_creator_stores_empty_profile_without_match():
    creator = _creator([COMP_PROFILE])
    creator._add_new_instance(
        "renderMain", {"folderPath": "/shot", "task": "anim"}
    )
    assert _profile_of(creator.added[0]) == {}


def test_creator_stores_empty_profile_without_profiles():
    creator = _creator([])
    creator._add_new_instance(
        "renderMain", {"folderPath": "/shot", "task": "comp"}
    )
    assert _profile_of(creator.added[0]) == {}


def test_creator_applies_output_module_profile():
    creator = _creator([DEFAULT_PROFILE])
    stub = _Stub([_module("renderMain.mov", "QuickTime")])
    creator._apply_output_module_settings(
        stub, 1, "renderMain", "local", DEFAULT_PROFILE
    )
    assert stub.applied == [(1, 1, "mp4")], stub.applied
    assert stub.writes == [(1, 1, "renderMain.mp4")], stub.writes


def test_creator_warns_about_manual_format():
    creator = _creator([COMP_PROFILE])
    stub = _Stub([_module("renderMain.mov", "QuickTime")])
    creator._apply_output_module_settings(
        stub, 1, "renderMain", "local", COMP_PROFILE
    )
    assert stub.applied == [(1, 1, "mp4")], stub.applied
    assert stub.writes == [(1, 1, "renderMain.mp4")], stub.writes
    assert any(
        "H.264 MP4" in message and "manually" in message
        for message in creator.log.messages
    ), creator.log.messages


def test_creator_skips_profile_for_existing_frames():
    creator = _creator([COMP_PROFILE])
    stub = _Stub([_module("renderMain.mov", "QuickTime")])
    creator._apply_output_module_settings(
        stub, 1, "renderMain", "frames", COMP_PROFILE
    )
    assert stub.writes == [], stub.writes


def test_creator_skips_profile_without_match():
    creator = _creator([])
    stub = _Stub([_module("renderMain.mov", "QuickTime")])
    creator._apply_output_module_settings(
        stub, 1, "renderMain", "local", None
    )
    assert stub.writes == [], stub.writes


def test_creator_stores_a_copy():
    creator = _creator([COMP_PROFILE])
    creator._add_new_instance(
        "renderMain", {"folderPath": "/shot", "task": "comp"}
    )
    _profile_of(creator.added[0])["output"]["label"] = "changed"
    assert COMP_PROFILE["output"]["label"] == "OpenEXR Sequence"


def _collect_instance(creator, instance_data):
    """Create an instance from the stubbed create context."""
    creator.identifier = "render"
    creator.sync_with_render_queue = False
    creator._handle_legacy = lambda data: data
    create_mod.cache_and_get_instances = lambda _creator: [instance_data]
    creator.collect_instances()
    return creator.added[0]


def test_creator_stores_profile_on_existing_instance():
    creator = _creator([DEFAULT_PROFILE, COMP_PROFILE])
    _collect_instance(creator, {
        "creator_identifier": "render",
        "members": [1],
        "folderPath": "/shot",
        "task": "comp",
    })
    assert _profile_of(creator.added[0]) == COMP_PROFILE


def test_creator_collects_profile_for_current_task():
    """The profile is resolved again on every collection."""
    creator = _creator([DEFAULT_PROFILE, COMP_PROFILE])
    _collect_instance(creator, {
        "creator_identifier": "render",
        "members": [1],
        "folderPath": "/shot",
        "task": "anim",
    })
    assert _profile_of(creator.added[0]) == DEFAULT_PROFILE


def test_update_instances_keeps_profile():
    """Updating an instance must not re-resolve the profile."""
    creator = _creator([DEFAULT_PROFILE, COMP_PROFILE])
    creator._add_new_instance(
        "renderMain", {"folderPath": "/shot", "task": "comp"}
    )
    instance = creator.added[0]
    instance.data["task"] = "anim"
    creator.update_instances([(instance, _Changes("task"))])
    assert _profile_of(instance) == COMP_PROFILE


def test_creator_keeps_profile_on_unrelated_change():
    creator = _creator([DEFAULT_PROFILE, COMP_PROFILE])
    creator._add_new_instance(
        "renderMain", {"folderPath": "/shot", "task": "comp"}
    )
    instance = creator.added[0]
    instance.data["task"] = "anim"
    creator.update_instances([(instance, _Changes("variant"))])
    assert _profile_of(instance) == COMP_PROFILE


# --- Settings ---------------------------------------------------------------

def _model_fields(file_name, class_name):
    path = ROOT / "server" / "settings" / file_name
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return [
                item.target.id
                for item in node.body
                if isinstance(item, ast.AnnAssign)
            ]
    raise AssertionError(f"{class_name} not found in {file_name}")


def test_validator_settings_are_basic_toggles_only():
    fields = _model_fields("publish_plugins.py", "ValidateOutputModuleModel")
    assert fields == ["enabled", "optional", "active"], fields


def test_create_render_settings_have_output_module_profiles():
    fields = _model_fields("creator_plugins.py", "CreateRenderPlugin")
    assert "output_module_profiles" in fields, fields


if __name__ == "__main__":
    sys.exit(run(globals()))
