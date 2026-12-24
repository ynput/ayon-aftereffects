from ayon_aftereffects import api
from ayon_aftereffects.api.lib import (
    get_background_layers,
    get_version_lock_name,
)


class BackgroundLoader(api.AfterEffectsLoader):
    """
        Load images from Background product base type
        Creates for each background separate folder with all imported images
        from background json AND automatically created composition with layers,
        each layer for separate image.

        For each load container is created and stored in project (.aep)
        metadata
    """
    label = "Load JSON Background"
    product_base_types = {"background"}
    product_types = product_base_types
    representations = {"*"}
    extensions = {"json"}

    def load(self, context, name=None, namespace=None, data=None):
        stub = self.get_stub()
        loaded_item_name = self._get_loaded_item_name(stub, context)

        path = self.filepath_from_context(context)
        layers = get_background_layers(path)
        if not layers:
            raise ValueError("No layers found in {}".format(path))

        loaded_item = stub.import_background(
            None, stub.LOADED_ICON + loaded_item_name, layers
        )

        if not loaded_item:
            raise ValueError(
                "Import background failed. "
                "Please contact support"
            )

        self[:] = [loaded_item]
        namespace = namespace or loaded_item_name

        return api.containerise(
            name,
            namespace,
            loaded_item,
            context,
            self.__class__.__name__
        )

    def update(self, container, context):
        stub = self.get_stub()
        product_name = context["product"]["name"]
        repre_entity = context["representation"]

        _ = container.pop("layer")

        loaded_item_name = self._get_loaded_item_name(
            stub, context, container["namespace"]
        )

        path = self.filepath_from_context(context)

        layers = get_background_layers(path)
        item_name = get_version_lock_name(
            stub.LOADED_ICON + loaded_item_name,
            container.get("version_locked") is True,
        )
        loaded_item = stub.reload_background(
            container["members"][1],
            item_name,
            layers
        )

        # update container
        container["representation"] = repre_entity["id"]
        container["name"] = product_name
        container["namespace"] = loaded_item_name
        container["members"] = loaded_item.members
        container["project_name"] = context["project"]["name"]

        stub.imprint(loaded_item.id, container)
