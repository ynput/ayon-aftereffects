from ayon_server.settings import (
    BaseSettingsModel,
    SettingsField,
    folder_types_enum,
    task_types_enum,
)

from .output_module import OutputPresetModel


class CollectReviewPluginModel(BaseSettingsModel):
    enabled: bool = SettingsField(True, title="Enabled")


class ValidateSceneSettingsModel(BaseSettingsModel):
    """Validate naming of products and layers"""

    # _isGroup = True
    enabled: bool = SettingsField(True, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(True, title="Active")
    skip_resolution_check: list[str] = SettingsField(
        default_factory=list,
        title="Skip Resolution Check for Tasks",
    )
    skip_timelines_check: list[str] = SettingsField(
        default_factory=list,
        title="Skip Timeline Check for Tasks",
    )


class ValidateFootageLocationModel(BaseSettingsModel):
    """Validate footage is stored inside the project roots"""

    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(True, title="Optional")
    active: bool = SettingsField(True, title="Active")


class OutputModuleProfileModel(BaseSettingsModel):
    """Render Queue Output Module settings for matching folders and tasks."""

    _layout = "expanded"
    name: str = SettingsField(
        "",
        title="Profile name",
        description="Used in log and validation messages.",
    )
    folder_types: list[str] = SettingsField(
        default_factory=list,
        title="Folder types",
        enum_resolver=folder_types_enum,
        description=(
            "Apply the profile to these folder types. Empty matches any "
            "folder type."
        ),
    )
    task_types: list[str] = SettingsField(
        default_factory=list,
        title="Task types",
        enum_resolver=task_types_enum,
        description=(
            "Apply the profile to these task types. Empty matches any task "
            "type, including instances created without a task."
        ),
    )
    output: OutputPresetModel = SettingsField(
        default_factory=OutputPresetModel,
        title="Output Module",
        description=(
            "Format, file name pattern and frame sequence settings the "
            "Render Queue item is validated against."
        ),
    )


class ValidateOutputModuleModel(BaseSettingsModel):
    """Validate format and file name of the Render Queue item"""

    enabled: bool = SettingsField(
        False,
        title="Enabled",
        description=(
            "Disabled by default: enable it per project once the Output "
            "Module profiles below match the studio Output Module settings."
        ),
    )
    optional: bool = SettingsField(True, title="Optional")
    active: bool = SettingsField(True, title="Active")
    output_module_profiles: list[OutputModuleProfileModel] = SettingsField(
        default_factory=list,
        title="Output Module profiles",
        description=(
            "Render Queue Output Module settings per folder and task type. "
            "The best matching profile is resolved at publish time from the "
            "instance's folder type and task type; a more specific profile "
            "wins over one with empty filters. Without a match the Output "
            "Module is not validated."
        ),
    )


class AfterEffectsPublishPlugins(BaseSettingsModel):
    CollectReview: CollectReviewPluginModel = SettingsField(
        default_factory=CollectReviewPluginModel,
        title="Collect Review",
    )
    ValidateSceneSettings: ValidateSceneSettingsModel = SettingsField(
        default_factory=ValidateSceneSettingsModel,
        title="Validate Scene Settings",
    )
    ValidateFootageLocation: ValidateFootageLocationModel = SettingsField(
        default_factory=ValidateFootageLocationModel,
        title="Validate Footage Location",
    )
    ValidateOutputModule: ValidateOutputModuleModel = SettingsField(
        default_factory=ValidateOutputModuleModel,
        title="Validate Output Module",
    )


AE_PUBLISH_PLUGINS_DEFAULTS = {
    "CollectReview": {
        "enabled": True
    },
    "ValidateSceneSettings": {
        "enabled": True,
        "optional": True,
        "active": True,
        "skip_resolution_check": [
            ".*"
        ],
        "skip_timelines_check": [
            ".*"
        ]
    },
    "ValidateOutputModule": {
        "enabled": True,
        "optional": True,
        "active": True,
        "output_module_profiles": [
            {
                "name": "Default H.264",
                "folder_types": [],
                "task_types": [],
                "output": {
                    "format": "H.264",
                    "name_pattern": "{product_name}",
                    "frame_sequence": "single_file",
                    "sequence": {
                        "frame_token_pattern": "_[#####]",
                        "padding": 5,
                    },
                },
            },
            {
                "name": "Compositing OpenEXR",
                "folder_types": [],
                "task_types": [],
                "output": {
                    "format": "OpenEXR Sequence",
                    "name_pattern": "{product_name}",
                    "frame_sequence": "sequence",
                    "sequence": {
                        "frame_token_pattern": "_[#####]",
                        "padding": 5,
                    },
                },
            },
        ],
    },
}
