import re
import copy
from ayon_core.lib import StringTemplate, TemplateUnsolved
from ayon_core.pipeline import LoaderPlugin
from ayon_core.pipeline.load import LoadError

from .launch_logic import get_stub
from ayon_aftereffects.api.lib import (
    get_unique_item_name,
    strip_loaded_icon,
)


class AfterEffectsLoader(LoaderPlugin):
    # Set from 'aftereffects/load/<plugin>/loaded_item_name_template'.
    loaded_item_name_template = "{folder[name]}_{product[name]}"
    settings_category = "aftereffects"
    # Set from 'aftereffects/load/<plugin>/unnumbered_first_item'.
    unnumbered_first_item = False
    # 'stub.get_items' arguments that list the items a new name must not
    # repeat.
    loaded_items_filter = {"comps": True}

    @staticmethod
    def get_stub():
        return get_stub()

    def remove(self, container):
        """
            Removes element from scene: deletes layer + removes from Headline
        Args:
            container (dict): container to be removed - used to get layer_id
        """
        stub = self.get_stub()
        item = container.pop("layer")
        stub.imprint(item.id, {})
        stub.delete_item(item.id)

    def switch(self, container, context):
        self.update(container, context)

    def _get_loaded_item_name(self, stub, context, current_name=None):
        """Return the name of the item that holds 'context'.

        The name is 'loaded_item_name_template' filled from 'context', then
        a number that keeps it unique, for example 'sh010_plateMain_001'.
        With 'unnumbered_first_item', the filled template alone is used
        while no other item has it. The loaded icon is not part of it.

        Args:
            stub (AfterEffectsServerStub): Connection to After Effects.
            context (dict): Representation context to load.
            current_name (str, optional): Name the item has now, when it is
                updated. It is kept if it is the filled template, with or
                without a number. A version change renames the item only if
                the template has a version key.

        Returns:
            str: Name for the item.

        Raises:
            LoadError: The template uses a key that 'context' cannot fill.
        """
        base_name = self._format_loaded_item_name(context)
        if current_name and base_name in (
            current_name,
            re.sub(r"_\d+$", "", current_name),
        ):
            return current_name

        existing_names = [
            strip_loaded_icon(item.name)
            for item in stub.get_items(**self.loaded_items_filter)
        ]
        if self.unnumbered_first_item and base_name not in existing_names:
            return base_name
        return get_unique_item_name(existing_names, base_name)

    def _format_loaded_item_name(self, context):
        folder = context["folder"]
        product = context["product"]

        data = copy.deepcopy(context)
        data_to_update = {
            "project": {
                "name": context["project"]["name"],
                "code": context["project"]["code"],
            },
            "folder": {
                "name": folder["name"],
                "type": folder.get("folderType"),
            },
            "product": {
                "name": product["name"],
                "type": product.get("productType"),
            },
            "representation": {"name": context["representation"].get("name")},
        }

        version = data["version"]["version"]

        # if user set {version[version]},
        # the copied data from data["version"]["version"] convert
        # to set the version of the exclusive version folder
        if version < 0:
            data["version"]["version"] = "hero"
        else:
            data["version"]["version"] = f"v{version:03d}"

        data.update(data_to_update)
        template = self.loaded_item_name_template
        try:
            return str(StringTemplate.format_strict_template(template, data))
        except TemplateUnsolved as exc:
            raise LoadError(
                "Setting 'aftereffects/load/"
                f"{self.__class__.__name__}/loaded_item_name_template' "
                f"cannot be filled: {exc}"
            ) from exc
