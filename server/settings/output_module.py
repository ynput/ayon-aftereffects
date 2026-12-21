"""Output Module presets for the After Effects Render Queue.

A preset describes the Output Module by what AYON can check and write:
the format, the output file name pattern and optional frame sequence
settings. The extension reports the format of the current Output Module,
and the output extension follows from the format, so the settings do not
repeat it.
"""
from ayon_server.settings import BaseSettingsModel, SettingsField


def image_format_enum():
    """Return the output formats After Effects can write.

    The list follows the Output File Types of the Output Module dialog
    (QuickTime, H.264, OpenEXR, PNG, TIFF, Targa, Photoshop, DPX, Cineon,
    AVI, ...) plus the audio formats. It is only used as a readable
    dropdown: the extension reports the real format of the Output Module.
    """
    return [
        {"label": "AIFF", "value": "AIFF"},
        {"label": "AVI", "value": "AVI"},
        {"label": "BMP Sequence", "value": "BMP Sequence"},
        {"label": "Cineon Sequence", "value": "Cineon Sequence"},
        {"label": "DPX/Cineon Sequence", "value": "DPX/Cineon Sequence"},
        {"label": "Filmstrip", "value": "Filmstrip"},
        {"label": "FLC", "value": "FLC"},
        {"label": "H.264", "value": "H.264"},
        {"label": "IFF Sequence", "value": "IFF Sequence"},
        {"label": "MP3", "value": "MP3"},
        {"label": "JPEG Sequence", "value": "JPEG Sequence"},
        {"label": "OpenEXR Sequence", "value": "OpenEXR Sequence"},
        {"label": "PNG Sequence", "value": "PNG Sequence"},
        {"label": "Photoshop Sequence", "value": "Photoshop Sequence"},
        {"label": "Radiance Sequence", "value": "Radiance Sequence"},
        {"label": "QuickTime", "value": "QuickTime"},
        {"label": "RLA Sequence", "value": "RLA Sequence"},
        {"label": "SGI Sequence", "value": "SGI Sequence"},
        {"label": "Targa Sequence", "value": "Targa Sequence"},
        {"label": "TIFF Sequence", "value": "TIFF Sequence"},
        {"label": "WAV", "value": "WAV"},
    ]


def frame_sequence_enum():
    """Return options for the conditional frame sequence toggle."""
    return [
        {"label": "Off", "value": "single_file"},
        {"label": "On", "value": "sequence"},
    ]


class FrameSequenceModel(BaseSettingsModel):
    """Frame sequence settings shown when Frame sequence is enabled."""

    _layout = "expanded"
    frame_token_pattern: str = SettingsField(
        "_[#####]",
        title="Frame token pattern",
        description=(
            "Appended to the file name pattern when Frame sequence is on. "
            "Must contain After Effects' '[#...]' token; the number of '#' "
            "characters is taken from Frame padding."
        ),
    )
    padding: int = SettingsField(
        5,
        title="Frame padding",
        ge=1,
        description="Number of digits in the '[#####]' token.",
    )


class OutputPresetModel(BaseSettingsModel):
    """Render Queue Output Module settings.

    Used by the Validate Output Module profiles. The matching profile is
    resolved at publish time from the instance folder and task type.
    """

    _layout = "expanded"
    format: str = SettingsField(
        "",
        enum_resolver=image_format_enum,
        title="Format",
        description=(
            "Format the Output Module must show, e.g. 'H.264' or "
            "'OpenEXR Sequence'. The extension decides the output extension "
            "and whether the format writes a frame sequence."
        ),
    )
    name_pattern: str = SettingsField(
        "{product_name}",
        title="File name pattern",
        description=(
            "Expected output file name. '{product_name}' is replaced with "
            "the product name. When Frame sequence is on, 'Frame token "
            "pattern' is appended automatically, so do not include '[#####]' "
            "here."
        ),
    )
    frame_sequence: str = SettingsField(
        "single_file",
        title="Frame sequence",
        enum_resolver=frame_sequence_enum,
        conditional_enum=True,
        description=(
            "Turn on when the format writes numbered frames and the file "
            "name needs a frame token."
        ),
    )
    sequence: FrameSequenceModel = SettingsField(
        default_factory=FrameSequenceModel,
        title="Frame sequence settings",
    )
