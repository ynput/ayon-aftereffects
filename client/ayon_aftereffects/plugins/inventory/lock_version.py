from __future__ import annotations

from typing import Any

from ayon_core.pipeline import InventoryAction

from ayon_aftereffects.api import get_stub
from ayon_aftereffects.api.lib import sync_version_lock_icons


def _set_version_locked(
    containers: list[dict[str, Any]], locked: bool
) -> None:
    """Store `version_locked` on each container in the project metadata.

    Metadata and items are read once and shared by every `imprint` call,
    which updates the matching container entry in place. The icons in the
    Project panel are updated to match.
    """
    stub = get_stub()
    items_meta = stub.get_metadata()
    all_items = stub.get_items(comps=True, folders=True, footages=True)

    for container in containers:
        stub.imprint(
            container["layer"].id,
            {"version_locked": locked},
            all_items=all_items,
            items_meta=items_meta,
        )
    sync_version_lock_icons()


class LockVersions(InventoryAction):
    label = "Lock versions"
    icon = "lock"
    color = "#ffffff"
    order = -1

    @staticmethod
    def is_compatible(container: dict[str, Any]) -> bool:
        return container.get("version_locked") is not True

    def process(self, containers: list[dict[str, Any]]) -> bool:
        to_lock = [
            container
            for container in containers
            if container.get("version_locked") is not True
        ]
        _set_version_locked(to_lock, True)
        return True


class UnlockVersions(InventoryAction):
    label = "Unlock versions"
    icon = "lock-open"
    color = "#ffffff"
    order = -1

    @staticmethod
    def is_compatible(container: dict[str, Any]) -> bool:
        return container.get("version_locked") is True

    def process(self, containers: list[dict[str, Any]]) -> bool:
        to_unlock = [
            container
            for container in containers
            if container.get("version_locked") is True
        ]
        _set_version_locked(to_unlock, False)
        return True
