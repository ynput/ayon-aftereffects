import re

from ayon_core.lib import StringTemplate, TemplateUnsolved
from ayon_core.pipeline import LoaderPlugin

from .launch_logic import get_stub
from ayon_aftereffects.api.lib import get_unique_item_name

DEFAULT_LOADED_ITEM_NAME_TEMPLATE = "{folder[name]}_{product[name]}"


class AfterEffectsLoader(LoaderPlugin):
    # Set from 'aftereffects/load/<plugin>/loaded_item_name_template'.
    loaded_item_name_template = DEFAULT_LOADED_ITEM_NAME_TEMPLATE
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
                without a number, so a version change does not rename it.

        Returns:
            str: Name for the item.

        Raises:
            ValueError: The template uses a key that 'context' cannot fill.
        """
        base_name = self._format_loaded_item_name(context)
        if current_name and base_name in (
            current_name,
            re.sub(r"_\d+$", "", current_name),
        ):
            return current_name

        existing_names = [
            item.name.replace(stub.LOADED_ICON, "")
            for item in stub.get_items(**self.loaded_items_filter)
        ]
        if self.unnumbered_first_item and base_name not in existing_names:
            return base_name
        return get_unique_item_name(existing_names, base_name)

    def _format_loaded_item_name(self, context):
        folder = context["folder"]
        product = context["product"]
        data = {
            "project": {"name": context["project"]["name"]},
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
        template = (
            self.loaded_item_name_template or DEFAULT_LOADED_ITEM_NAME_TEMPLATE
        )
        try:
            return str(StringTemplate.format_strict_template(template, data))
        except TemplateUnsolved as exc:
            raise ValueError(
                "Setting 'aftereffects/load/"
                f"{self.__class__.__name__}/loaded_item_name_template' "
                f"cannot be filled: {exc}"
            ) from exc
