from __future__ import annotations
import os
import json
import contextlib
import pyblish.api
import pyblish.util
from typing import Union

from qtpy import QtCore

from ayon_core.pipeline.context_tools import get_current_task_entity
from ayon_core.lib import Logger

from .ws_stub import AfterEffectsServerStub, get_stub

log = Logger.get_logger(__name__)


def raise_window_to_front(window):
    """Show a window, restore it if minimized and bring it to the front.

    Panel clicks go to After Effects, so this process does not own the
    foreground and Windows ignores 'activateWindow', leaving the window
    behind After Effects. Briefly making the window stay on top lifts it
    above After Effects without it staying on top afterwards.

    Args:
        window (QtWidgets.QWidget): Window to bring to the front.
    """
    window.show()
    window.setWindowState(
        (window.windowState() & ~QtCore.Qt.WindowMinimized)
        | QtCore.Qt.WindowActive
    )
    handle = window.windowHandle()
    flags = handle.flags()
    handle.setFlags(flags | QtCore.Qt.WindowStaysOnTopHint)
    handle.setFlags(flags)
    window.raise_()
    window.activateWindow()


@contextlib.contextmanager
def maintained_selection():
    """Maintain selection during context."""
    selection = get_stub().get_selected_items(True, False, False)
    try:
        yield selection
    finally:
        pass


def get_extension_manifest_path():
    return os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "extension",
        "CSXS",
        "manifest.xml"
    )


def get_unique_item_name(items, name):
    """Return 'name' with the next free number as a suffix.

    Looks at the existing names of the form '<name>_<number>' and returns
    one more than the highest number. So a deleted or renamed item never
    makes the new name repeat an existing one. Names with a suffix that is
    not a number, such as '<name>_old', are ignored.

    Args:
        items (Iterable[str]): Names of the existing items.
        name (str): Base name, without the number suffix.

    Returns:
        str: '<name>_<NNN>', for example 'sh010_plateMain_003'.
    """
    highest = 0
    for item in items:
        base, _, number = item.rpartition("_")
        if base == name and number.isdecimal():
            highest = max(highest, int(number))

    return f"{name}_{highest + 1:03d}"


def strip_loaded_icon(name: str) -> str:
    """Return an item name without its loaded or locked icon."""
    for icon in (
        AfterEffectsServerStub.LOADED_ICON,
        AfterEffectsServerStub.LOCKED_ICON,
    ):
        if name.startswith(icon):
            return name.removeprefix(icon)
    return name


def get_version_lock_name(name: str, locked: bool) -> str:
    """Return the item name with the icon that matches the lock state.

    The rest of the name is kept, so a name the artist changed survives. An
    unlocked item only changes if it has the locked icon.

    Args:
        name (str): Current item name, with or without an icon.
        locked (bool): Whether the loaded version is locked.

    Returns:
        str: For example '🔒sh010_plateMain_001' for a locked version.
    """
    if locked:
        return AfterEffectsServerStub.LOCKED_ICON + strip_loaded_icon(name)
    if name.startswith(AfterEffectsServerStub.LOCKED_ICON):
        return AfterEffectsServerStub.LOADED_ICON + strip_loaded_icon(name)
    return name


def sync_version_lock_icons() -> None:
    """Make the icons in the Project panel match the stored version locks.

    The project metadata decides, so this also repairs icons that an undo, a
    duplicated footage item or an older addon version left wrong. Only items
    with a wrong icon are renamed.
    """
    stub = get_stub()
    locked_by_id = {}
    published_ids = set()
    for meta in stub.get_metadata():
        members = [int(member) for member in meta.get("members") or []]
        if "container" in meta.get("id", ""):
            # A background lists its folder and comp first, then its layers,
            # which are matched by file name and must keep their names.
            for item_id in members[:2]:
                locked_by_id[item_id] = meta.get("version_locked") is True
        else:
            published_ids.update(members[:1])

    for item in stub.get_items(comps=True, folders=True, footages=True):
        item_id = int(item.id)
        # The name of a published comp ends up in rendered file names.
        if item_id in published_ids:
            continue

        locked = locked_by_id.get(item_id)
        if locked is None:
            # A copy of a loaded footage item has no container. Items without
            # a file can have the same symbol in a name the artist chose.
            if not item.path:
                continue
            locked = False

        name = get_version_lock_name(item.name, locked)
        if name != item.name:
            stub.rename_item(item.id, name)


def get_background_layers(file_url):
    """
        Pulls file name from background json file, enrich with folder url for
        AE to be able import files.

        Order is important, follows order in json.

        Args:
            file_url (str): abs url of background json

        Returns:
            (list): of abs paths to images
    """
    with open(file_url) as json_file:
        data = json.load(json_file)

    layers = list()
    bg_folder = os.path.dirname(file_url)
    for child in data['children']:
        if child.get("filename"):
            layers.append(os.path.join(bg_folder, child.get("filename")).
                          replace("\\", "/"))
        else:
            for layer in child['children']:
                if layer.get("filename"):
                    layers.append(os.path.join(bg_folder,
                                               layer.get("filename")).
                                  replace("\\", "/"))
    return layers


def get_entity_attributes(entity: dict) -> dict[str, Union[float, int]]:
    """Get attributes of folder or task entity.

    Returns:
        dict: Scene data.

    """
    attrib: dict = entity["attrib"]
    fps = attrib.get("fps", 0)
    frame_start = attrib.get("frameStart", 0)
    frame_end = attrib.get("frameEnd", 0)
    handle_start = attrib.get("handleStart", 0)
    handle_end = attrib.get("handleEnd", 0)
    resolution_width = attrib.get("resolutionWidth", 0)
    resolution_height = attrib.get("resolutionHeight", 0)
    duration = (frame_end - frame_start + 1) + handle_start + handle_end

    return {
        "fps": fps,
        "frameStart": frame_start,
        "frameEnd": frame_end,
        "handleStart": handle_start,
        "handleEnd": handle_end,
        "resolutionWidth": resolution_width,
        "resolutionHeight": resolution_height,
        "duration": duration
    }


def set_settings(
        frames, resolution, comp_ids=None, print_msg=True, entity=None):
    """Sets number of frames and resolution to selected comps.

    Args:
        frames (bool): True if set frame info
        resolution (bool): True if set resolution
        comp_ids (list[int]): specific composition ids, if empty
            it tries to look for currently selected
        print_msg (bool): True throw JS alert with msg
        entity (Optional[dict]): Entity to use attributes from to define the
            frame range, fps and resolution from. If not provided, current
            task entity is used.
    """
    frame_start = frames_duration = fps = width = height = None

    if entity is None:
        entity = get_current_task_entity()
    settings = get_entity_attributes(entity)

    msg = ''
    if frames:
        frame_start = settings["frameStart"] - settings["handleStart"]
        frames_duration = settings["duration"]
        fps = settings["fps"]
        msg += f"frame start:{frame_start}, duration:{frames_duration}, "\
               f"fps:{fps}"
    if resolution:
        width = settings["resolutionWidth"]
        height = settings["resolutionHeight"]
        msg += f"width:{width} and height:{height}"

    stub = get_stub()
    if not comp_ids:
        comps = stub.get_selected_items(True, False, False)
        comp_ids = [comp.id for comp in comps]
    if not comp_ids:
        stub.print_msg("Select at least one composition to apply settings.")
        return

    for comp_id in comp_ids:
        comp_msg = f"Setting for comp {comp_id} " + msg
        log.debug(comp_msg)
        stub.set_comp_properties(comp_id, frame_start, frames_duration,
                                 fps, width, height)
        if print_msg:
            stub.print_msg(comp_msg)


def find_close_plugin(close_plugin_name, log):
    if close_plugin_name:
        plugins = pyblish.api.discover()
        for plugin in plugins:
            if plugin.__name__ == close_plugin_name:
                return plugin

    log.debug("Close plugin not found, app might not close.")


def publish_in_test(log, close_plugin_name=None):
    """Loops through all plugins, logs to console. Used for tests.

    Args:
        log (Logger)
        close_plugin_name (Optional[str]): Name of plugin with responsibility
            to close application.
    """

    # Error exit as soon as any error occurs.
    error_format = "Failed {plugin.__name__}: {error} -- {error.traceback}"
    close_plugin = find_close_plugin(close_plugin_name, log)

    for result in pyblish.util.publish_iter():
        for record in result["records"]:
            # Why do we log again? pyblish logger is logging to stdout...
            log.info("{}: {}".format(result["plugin"].label, record.msg))

        if not result["error"]:
            continue

        # QUESTION We don't break on error?
        error_message = error_format.format(**result)
        log.error(error_message)
        if close_plugin:  # close host app explicitly after error
            context = pyblish.api.Context()
            try:
                close_plugin().process(context)
            except Exception as exp:
                log.error(exp)
