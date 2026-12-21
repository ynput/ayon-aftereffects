"""Stand-ins for the After Effects connection, shared by the tests."""

from types import SimpleNamespace

from ayon_aftereffects.api.ws_stub import AfterEffectsServerStub

ICON = AfterEffectsServerStub.LOADED_ICON


class FakeStub:
    """Lists project items by kind and records the name a loader writes."""

    LOADED_ICON = ICON

    def __init__(self, footages=(), comps=()):
        self.items_by_kind = {
            "footages": self._make_items(footages),
            "comps": self._make_items(comps),
            "folders": [],
        }
        self.written_name = None

    @staticmethod
    def _make_items(names):
        return [
            SimpleNamespace(id=index, name=f"{ICON}{name}")
            for index, name in enumerate(names)
        ]

    def get_items(self, comps, folders=False, footages=False):
        wanted = {"comps": comps, "folders": folders, "footages": footages}
        return [
            item
            for kind, items in self.items_by_kind.items()
            if wanted[kind]
            for item in items
        ]

    def replace_item(self, item_id, path, item_name):
        self.written_name = item_name

    def reload_background(self, comp_id, item_name, layers):
        self.written_name = item_name
        return SimpleNamespace(id=comp_id, members=[comp_id])

    def imprint(self, item_id, data, all_items=None, items_meta=None):
        pass


def make_context(
    folder_name="sh010", product_name="plateMain", version_name="v003"
):
    return {
        "project": {"name": "demo"},
        "folder": {
            "name": folder_name,
            "folderType": "Shot",
            "path": f"/shots/{folder_name}",
        },
        "product": {"name": product_name, "productType": "plate"},
        "version": {"name": version_name},
        "representation": {"id": "repre-id", "name": "exr"},
    }
