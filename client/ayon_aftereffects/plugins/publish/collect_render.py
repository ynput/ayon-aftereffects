from __future__ import annotations
import os
import tempfile
from typing import Any

import attr
import pyblish.api

from ayon_core.pipeline import publish
from ayon_core.pipeline.publish import PublishError, RenderInstance

from ayon_aftereffects.api import get_stub


@attr.s
class AERenderInstance(RenderInstance):
    # extend generic, composition name is needed
    comp_name: str = attr.ib(default=None)
    comp_id: int = attr.ib(default=None)
    fps: float = attr.ib(default=None)
    projectEntity: dict = attr.ib(default=None)
    stagingDir: str = attr.ib(default=None)
    app_version: str = attr.ib(default=None)
    publish_attributes: dict[str, Any] = attr.ib(default={})
    render_queue_file_paths: list[str] = attr.ib(default=[])
    #: Frames the Render Queue item renders, None when it cannot be read.
    render_queue_frame_count: int = attr.ib(default=None)


class CollectAERender(publish.AbstractCollectRender):
    """Prepares RenderInstance.

    RenderInstance is meant to replace simple dictionaries to provide code
    assist and typing. (Currently used only in AE, Harmony though.)

    This must run after `collect_review`, but before Deadline plugins (which
    should be run only on renderable instances.)
    """

    order = pyblish.api.CollectorOrder + 0.125
    label = "Collect After Effects Render Layers"
    hosts = ["aftereffects"]

    padding_width = 6
    rendered_extension = 'png'

    _stub = None

    @classmethod
    def get_stub(cls):
        if not cls._stub:
            cls._stub = get_stub()
        return cls._stub

    def get_instances(
        self, context: pyblish.api.Context
    ) -> list[AERenderInstance]:
        instances = []

        stub = CollectAERender.get_stub()

        app_version = stub.get_app_version()
        app_version = app_version[0:4]

        current_file = context.data["currentFile"]
        version = context.data.get("version")
        if version is None:
            raise PublishError(
                "Workfile version was not collected.",
                title="Missing workfile version",
                description=(
                    "The version of the workfile could not be collected, "
                    "so the render can't be versioned.\n\n"
                    "- Check that the workfile name has a version, "
                    "like `sh010_comp_v001.aep`.\n"
                    "- Ask your AYON admin to check that `aftereffects` is "
                    "listed in **Core > Publish plugins > Collect Version "
                    "from Workfile > Host names** (*Collect Scene Version* "
                    "in older AYON releases)."
                ),
            )

        project_entity = context.data["projectEntity"]

        compositions = stub.get_items(True)
        compositions_by_id = {item.id: item for item in compositions}
        queued_comp_ids = None
        for inst in context:
            if not inst.data.get("active", True):
                continue

            product_base_type = inst.data.get("productBaseType")
            product_type = inst.data["productType"]
            if not product_base_type:
                product_base_type = product_type
            if product_base_type != "render":
                continue

            comp_id = int(inst.data["members"][0])
            comp_info = stub.get_comp_properties(comp_id)

            if not comp_info:
                self.log.warning("Orphaned instance, deleting metadata")
                inst_id = inst.data.get("instance_id") or str(comp_id)
                stub.remove_instance(inst_id)
                continue

            frame_start = comp_info.frameStart
            frame_end = round(comp_info.frameStart +
                              comp_info.framesDuration) - 1
            fps = comp_info.frameRate
            # TODO add resolution when supported by extension

            task_name = inst.data.get("task")

            try:
                render_queue = stub.get_render_info(comp_id)
                queue_error = "No file extension set in Render Queue"
            except ValueError as exc:
                render_queue = []
                queue_error = str(exc)
            if not render_queue:
                # left for ValidateRenderQueue to report, so a broken queue
                # for one comp does not stop collecting the others
                if queued_comp_ids is None:
                    queued_comp_ids = [
                        item.id for item in stub.get_render_queue_comps()
                    ]
                comp = compositions_by_id.get(comp_id)
                inst.data.update({
                    "comp_id": comp_id,
                    "comp_name": comp.name if comp else str(comp_id),
                    "render_queue_error": queue_error,
                    "render_queue_item_count": queued_comp_ids.count(comp_id),
                })
                self.log.warning(
                    f"Render Queue problem for '{inst.data['comp_name']}': "
                    f"{queue_error}"
                )
                continue
            render_item = render_queue[0]

            # The Render Queue item renders its own time span, which can be
            # shorter than the composition, e.g. a custom render range.
            queue_frame_count = None
            time_span_duration = getattr(
                render_item, "time_span_duration", None
            )
            if time_span_duration:
                queue_frame_count = max(
                    1, int(round(time_span_duration * fps))
                )

            instance_families = inst.data.get("families", [])
            if product_base_type not in instance_families:
                instance_families.append(product_base_type)
            product_name = inst.data["productName"]

            instance = AERenderInstance(
                productType=product_type,
                productBaseType=product_base_type,
                family=product_base_type,
                families=instance_families,
                version=version,
                time="",
                source=current_file,
                label=f"{product_name} - {product_base_type}",
                productName=product_name,
                folderPath=inst.data["folderPath"],
                task=task_name,
                attachTo=False,
                setMembers='',
                publish=True,
                name=product_name,
                resolutionWidth=render_item.width,
                resolutionHeight=render_item.height,
                pixelAspect=comp_info.pixelAspect,
                tileRendering=False,
                tilesX=0,
                tilesY=0,
                review="review" in instance_families,
                frameStart=frame_start,
                frameEnd=frame_end,
                frameStep=1,
                fps=fps,
                app_version=app_version,
                publish_attributes=inst.data.get("publish_attributes", {}),
                # one path per output module, could be multiple
                render_queue_file_paths=[
                    item.file_name for item in render_queue
                ],
                render_queue_frame_count=queue_frame_count,
                # The source instance this render instance replaces
                source_instance=inst
            )

            comp = compositions_by_id.get(comp_id)
            if not comp:
                raise ValueError("There is no composition for item {}".
                                 format(comp_id))
            instance.outputDir = self._get_output_dir(instance)
            instance.comp_name = comp.name
            instance.comp_id = comp_id

            creator_attributes = inst.data["creator_attributes"]
            if creator_attributes["render_target"] == "local":
                # for local renders
                instance = self._update_for_local(instance, project_entity)
            elif creator_attributes["render_target"] == "farm":
                fam = "render.farm"
                if fam not in instance.families:
                    instance.families.append(fam)
                instance.renderer = "aerender"
                instance.farm = True  # to skip integrate
                if "review" in instance.families:
                    # to skip ExtractReview locally
                    instance.families.remove("review")

            instances.append(instance)

        return instances

    def get_expected_files(self, render_instance):
        """
            Returns list of rendered files that should be created by
            Deadline. These are not published directly, they are source
            for later 'submit_publish_job'.

        Args:
            render_instance (AERenderInstance): to pull anatomy and parts used
                in url

        Returns:
            (list) of absolute urls to rendered file
        """
        start = render_instance.frameStart
        end = render_instance.frameEnd

        base_dir = self._get_output_dir(render_instance)
        expected_files = []
        for file_name in render_instance.render_queue_file_paths:
            _, ext = os.path.splitext(os.path.basename(file_name))
            ext = ext.replace('.', '')
            version_str = "v{:03d}".format(render_instance.version)
            if "#" not in file_name:  # single frame (mov)
                file_name = "{}_{}.{}".format(
                    render_instance.productName,
                    version_str,
                    ext
                )
                file_path = os.path.join(base_dir, file_name)
                expected_files.append(file_path)
            else:
                for frame in range(start, end + 1):
                    file_name = "{}_{}.{}.{}".format(
                        render_instance.productName,
                        version_str,
                        str(frame).zfill(self.padding_width),
                        ext
                    )

                    file_path = os.path.join(base_dir, file_name)
                    expected_files.append(file_path)
        return expected_files

    def _get_output_dir(self, render_instance):
        """Return dir path of rendered files, used in submit_publish_job
        for metadata.json location. Should be in separate folder inside work
        area.

        Args:
            render_instance (AERenderInstance): The render instance.

        Returns:
            (str): absolute path to rendered files
        """
        # render to folder of workfile
        base_dir = os.path.dirname(render_instance.source)
        file_name, _ = os.path.splitext(
            os.path.basename(render_instance.source))
        base_dir = os.path.join(base_dir, 'renders', 'aftereffects', file_name)

        # for submit_publish_job
        return base_dir

    def _update_for_local(self, instance, project_entity):
        """Update old saved instances to current publishing format"""
        instance.stagingDir = tempfile.mkdtemp()
        instance.projectEntity = project_entity
        fam = "render.local"
        if fam not in instance.families:
            instance.families.append(fam)

        return instance
