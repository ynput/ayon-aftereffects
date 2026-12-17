from ayon_server.settings import BaseSettingsModel, SettingsField

DEFAULT_LOADED_ITEM_NAME_TEMPLATE = "{folder[name]}_{product[name]}"


class LoaderPluginModel(BaseSettingsModel):
    loaded_item_name_template: str = SettingsField(
        DEFAULT_LOADED_ITEM_NAME_TEMPLATE,
        title="Loaded item name",
        description=(
            "Name of the loaded item in the Project panel. AYON adds the "
            "loaded icon before it and a number after it, for example "
            "'_001', so the name stays unique. Available keys: "
            "{project[name]}, {folder[name]}, {folder[type]}, "
            "{product[name]}, {product[type]}, {representation[name]}. "
            "If the value is empty, the default is used."
        ),
        placeholder=DEFAULT_LOADED_ITEM_NAME_TEMPLATE,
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
    },
    "BackgroundLoader": {
        "loaded_item_name_template": DEFAULT_LOADED_ITEM_NAME_TEMPLATE,
    },
}
