"""Tests for the Output Module validator profile flow.

`ValidateOutputModule` resolves its own 'Output Module profiles' against
the instance `folderEntity` and `taskEntity` at publish time.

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
# Load RenderCreator to confirm it still imports cleanly without profile code
_load_plugin("create_render", "create", "create_render.py")
ValidateOutputModule = validate_mod.ValidateOutputModule
ValidateOutputModule.log = _Log()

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


def _instance(folder_type="Shot", task_type="Compositing"):
    data = {
        "productName": "renderMain",
        "comp_id": 1,
        "comp_name": "renderMain",
        "render_queue_file_paths": ["renderMain_[#####].exr"],
        "folderEntity": {"folderType": folder_type},
    }
    if task_type is not None:
        data["taskEntity"] = {"taskType": task_type}
    return _Instance(data)


def _module(file_name, fmt="OpenEXR"):
    return {"index": 1, "file_name": file_name, "format": fmt, "codec": ""}


# --- ValidateOutputModule ---------------------------------------------------

def test_no_profiles_skips_validation():
    ValidateOutputModule.output_module_profiles = []
    STUB.modules = [_module("wrong.mov", "QuickTime")]
    instance = _instance()
    assert ValidateOutputModule._get_presets(instance) == []
    ValidateOutputModule().process(instance)


def test_no_matching_profile_skips_validation():
    ValidateOutputModule.output_module_profiles = [COMP_PROFILE]
    STUB.modules = [_module("wrong.mov", "QuickTime")]
    instance = _instance(task_type="Animation")
    assert ValidateOutputModule._get_presets(instance) == []
    ValidateOutputModule().process(instance)


def test_most_specific_profile_wins():
    ValidateOutputModule.output_module_profiles = [
        DEFAULT_PROFILE,
        COMP_PROFILE,
    ]
    presets = ValidateOutputModule._get_presets(
        _instance(task_type="Compositing")
    )
    assert [p["format"] for p in presets] == ["OpenEXR"]


def test_generic_profile_used_for_other_tasks():
    ValidateOutputModule.output_module_profiles = [
        DEFAULT_PROFILE,
        COMP_PROFILE,
    ]
    presets = ValidateOutputModule._get_presets(
        _instance(task_type="Animation")
    )
    assert [p["format"] for p in presets] == ["H.264"]


def test_without_task_entity_uses_generic_profile():
    ValidateOutputModule.output_module_profiles = [
        DEFAULT_PROFILE,
        COMP_PROFILE,
    ]
    presets = ValidateOutputModule._get_presets(_instance(task_type=None))
    assert [p["format"] for p in presets] == ["H.264"]


def test_get_presets_returns_deep_copy():
    ValidateOutputModule.output_module_profiles = [COMP_PROFILE]
    presets = ValidateOutputModule._get_presets(_instance())
    presets[0]["sequence"]["padding"] = 99
    assert COMP_PROFILE["output"]["sequence"]["padding"] == 5


def test_matching_output_module_passes():
    ValidateOutputModule.output_module_profiles = [COMP_PROFILE]
    STUB.modules = [_module("renderMain_[#####].exr")]
    ValidateOutputModule().process(_instance())


def test_wrong_format_fails():
    ValidateOutputModule.output_module_profiles = [COMP_PROFILE]
    STUB.modules = [_module("renderMain.mov", "QuickTime")]
    try:
        ValidateOutputModule().process(_instance())
    except _PublishXmlValidationError as exc:
        assert exc.key == "not_allowed", exc.key
        assert "openexr" in exc.formatting_data["allowed"].lower()
    else:
        raise AssertionError("Wrong format was not reported")


def test_wrong_name_fails():
    ValidateOutputModule.output_module_profiles = [COMP_PROFILE]
    STUB.modules = [_module("comp_v001_[#####].exr")]
    try:
        ValidateOutputModule().process(_instance())
    except _PublishXmlValidationError as exc:
        assert exc.key == "name", exc.key
    else:
        raise AssertionError("Wrong name was not reported")


def test_repair_uses_matching_profile():
    ValidateOutputModule.output_module_profiles = [COMP_PROFILE]
    STUB.modules = [_module("comp_v001_[#####].exr")]
    STUB.writes = []
    ValidateOutputModule.repair(_instance())
    assert STUB.writes == [(1, 1, "renderMain_[#####].exr")], STUB.writes


def test_repair_without_match_writes_nothing():
    ValidateOutputModule.output_module_profiles = [COMP_PROFILE]
    STUB.modules = [_module("comp_v001_[#####].exr")]
    STUB.writes = []
    ValidateOutputModule.repair(_instance(task_type="Animation"))
    assert STUB.writes == []


def test_validator_has_output_module_profiles_attr():
    assert hasattr(ValidateOutputModule, "output_module_profiles")
    assert not hasattr(ValidateOutputModule, "presets")
    assert not hasattr(ValidateOutputModule, "check_format")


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


def test_validator_settings_have_output_module_profiles():
    fields = _model_fields("publish_plugins.py", "ValidateOutputModuleModel")
    assert fields == [
        "enabled",
        "optional",
        "active",
        "output_module_profiles",
    ], fields


def test_create_render_settings_have_no_output_module_profiles():
    fields = _model_fields("creator_plugins.py", "CreateRenderPlugin")
    assert "output_module_profiles" not in fields, fields


def test_output_preset_model_fields():
    fields = _model_fields("output_module.py", "OutputPresetModel")
    assert fields == [
        "format",
        "name_pattern",
        "frame_sequence",
        "sequence",
    ], fields


def test_frame_sequence_model_fields():
    fields = _model_fields("output_module.py", "FrameSequenceModel")
    assert fields == ["frame_token_pattern", "padding"], fields


if __name__ == "__main__":
    sys.exit(run(globals()))
