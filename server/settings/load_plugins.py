from ayon_server.settings import BaseSettingsModel, SettingsField

DEFAULT_LOADED_ITEM_NAME_TEMPLATE = "{folder[name]}_{product[name]}"


class LoaderPluginModel(BaseSettingsModel):
    loaded_item_name_template: str = SettingsField(
        DEFAULT_LOADED_ITEM_NAME_TEMPLATE,
        title="Loaded item name",
        description=(
            "Name of the loaded item in the Project panel."
            "If the value is empty, the default is used."
        ),
        placeholder=DEFAULT_LOADED_ITEM_NAME_TEMPLATE,
    )
    unnumbered_first_item: bool = SettingsField(
        False,
        title="Leave the first item unnumbered",
        description=(
            "Name the first loaded item without a number, for example "
            "'sh010_plateMain'. Numbering starts at _001 while an item "
            "has that name."
        ),
    )


class AfterEffectsLoadPlugins(BaseSettingsModel):
    FileLoader: LoaderPluginModel = SettingsField(
        default_factory=LoaderPluginModel,
        title="Load file",
    )
    BackgroundLoader: LoaderPluginModel = SettingsField(
        default_factory=LoaderPluginModel,
        title="Load JSON Background",
    )


AE_LOAD_PLUGINS_DEFAULTS = {
    "FileLoader": {
        "loaded_item_name_template": DEFAULT_LOADED_ITEM_NAME_TEMPLATE,
        "unnumbered_first_item": False,
    },
    "BackgroundLoader": {
        "loaded_item_name_template": DEFAULT_LOADED_ITEM_NAME_TEMPLATE,
        "unnumbered_first_item": False,
    },
}
