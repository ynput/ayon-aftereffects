"""Validate the Render Queue Output Module of render instances.

The Output Module of a Render Queue item decides the format, the codec
and the output file name. AYON only rewrites the output folder, so a
wrong format or a file name that does not match the product name is
discovered too late - after the render has finished.

The expected Output Module comes from the 'Output Module profiles' of
the Create Render settings. `RenderCreator` stores the profile matching
the folder and task type of the instance in its transient data.

Requires the AYON extension to provide `getOutputModuleInfo`. With an
older extension only the file name and the extension are validated.
"""

from __future__ import annotations

import pyblish.api

from ayon_core.pipeline import (
    OptionalPyblishPluginMixin,
    PublishXmlValidationError,
)
from ayon_core.pipeline.publish import RepairAction

from ayon_aftereffects.api import get_stub
from ayon_aftereffects.api.output_module import (
    build_repair,
    validate_output_modules,
)
from ayon_aftereffects.api.ws_stub import ConnectionNotEstablishedYet

#: Maps a problem key to the matching id in `validate_output_module.xml`.
ERROR_KEYS = {
    "missing": "main",
    "missing_name": "main",
    "name": "name",
    "extension": "extension",
    "sequence": "sequence",
    "appended": "sequence",
    "padding": "sequence",
    "single_file": "sequence",
    "not_allowed": "not_allowed",
    "format": "not_allowed",
    "manual": "not_allowed",
    "codec": "not_allowed",
}


class ValidateOutputModule(
    OptionalPyblishPluginMixin, pyblish.api.InstancePlugin
):
    """Check format, codec and file name of the Render Queue item.

    Each Output Module of the instance composition is compared with the
    Output Module profile matching the instance context: format, codec,
    extension, file name and the `[#####]` frame token.

    Profiles are configured in the Create Render settings, the matching
    one is passed in
    `instance.data["transientData"]["output_module_profile"]`. Without a
    matching profile there is nothing to validate.

    The plugin is disabled by default. Enable it per project once the
    profiles match the studio Output Module settings, otherwise
    existing productions with different naming would fail validation.
    """

    order = pyblish.api.ValidatorOrder + 0.05
    label = "Validate Output Module"
    families = ["render"]
    hosts = ["aftereffects"]
    settings_category = "aftereffects"
    actions = [RepairAction]

    optional = True

    def process(self, instance):
        """Check all Output Modules of the instance composition.

        Args:
            instance (pyblish.api.Instance): Publish instance.

        Raises:
            PublishXmlValidationError: When an Output Module does not
                match the Output Module profile.
        """
        if not self.is_active(instance.data):
            return

        presets = self._get_presets(instance)
        if not presets:
            return

        problems = validate_output_modules(
            instance.data.get("productName", ""),
            self._collect_modules(instance),
            presets,
        )
        if not problems:
            return

        messages = [problem.message for problem in problems]
        first = problems[0]
        raise PublishXmlValidationError(
            self,
            "\n".join(messages),
            key=ERROR_KEYS.get(first.key, "main"),
            formatting_data={
                "comp_name": instance.data.get("comp_name", ""),
                "product_name": instance.data.get("productName", ""),
                "problems": "<br/>".join(messages),
                "allowed": first.fields.get("allowed", ""),
                "actual": first.fields.get("actual", ""),
                "expected": first.fields.get("expected", ""),
                "index": first.fields.get("index", 1),
            },
        )

    @classmethod
    def repair(cls, instance):
        """Write the Output Module settings the instance should have.

        A classmethod: `RepairAction` calls it on the plugin class, not
        on an instance. The expected preset is read from the instance
        transient data, same as in `process`.

        Args:
            instance (pyblish.api.Instance): Publish instance.
        """
        presets = cls._get_presets(instance)
        modules = cls._collect_modules(instance)
        plan = build_repair(
            instance.data.get("productName", ""),
            modules,
            presets,
        )
        for note in plan.notes:
            cls.log.warning(note)

        if not plan.writes:
            cls.log.info("Nothing to repair automatically.")
            return

        comp_id = instance.data.get("comp_id")
        try:
            stub = get_stub()
        except ConnectionNotEstablishedYet:
            cls.log.warning(
                "Not connected to After Effects, cannot repair the Output "
                "Module."
            )
            return

        for write in plan.writes:
            try:
                result = stub.fix_output_module(
                    comp_id,
                    write["index"],
                    write["file_name"],
                    extension=write["extension"],
                    codec=write["codec"],
                )
            except Exception:
                cls.log.warning(
                    "Cannot write Output Module %s. Is the AYON extension "
                    "up to date?",
                    write["index"],
                    exc_info=True,
                )
                continue

            if result.get("error"):
                cls.log.warning(result["error"])
                continue

            written = result.get("file_name") or write["file_name"]
            cls.log.info(
                "Output Module %s set to %s.", write["index"], written
            )

    @classmethod
    def _get_presets(cls, instance):
        """Return the Output Module preset expected for the instance.

        `RenderCreator` stores the Create Render 'Output Module profile'
        matching the instance context in its transient data. An empty
        output label falls back to the profile name, so validation
        messages stay readable.

        Args:
            instance (pyblish.api.Instance): Publish instance.

        Returns:
            list[dict]: The profile preset, or an empty list when no
                profile matches the instance context.
        """
        transient_data = instance.data.get("transientData", {})
        profile = transient_data.get("output_module_profile", {})
        preset = profile.get("output", {})
        if not preset:
            cls.log.debug(
                "No Create Render Output Module profile matches the "
                "instance context."
            )
            return []

        if not preset.get("label", "").strip():
            preset["label"] = profile.get("name", "")
        return [preset]

    @classmethod
    def _collect_modules(cls, instance):
        """Return Output Module records for the instance composition.

        Falls back to the file names already collected by
        `CollectAERender` when the extension cannot report the full
        Output Module settings, so name checks still run.

        Args:
            instance (pyblish.api.Instance): Publish instance.

        Returns:
            list[dict]: One record per Output Module.
        """
        file_paths = instance.data.get("render_queue_file_paths", [])
        fallback = [
            {"index": index + 1, "file_name": path}
            for index, path in enumerate(file_paths)
        ]

        comp_id = instance.data.get("comp_id")
        if comp_id is None:
            return fallback

        try:
            modules = get_stub().get_output_module_info(comp_id)
        except ConnectionNotEstablishedYet:
            cls.log.warning(
                "Not connected to After Effects, checking output file "
                "names only."
            )
            return fallback
        except Exception:
            cls.log.warning(
                "Cannot read Output Module settings, checking output "
                "file names only. Is the AYON extension up to date?",
                exc_info=True,
            )
            return fallback

        return modules or fallback
