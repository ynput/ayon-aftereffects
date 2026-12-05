"""Output Module checks for the After Effects Render Queue.

A Render Queue item stores the file format, the codec and the output file
name in its Output Module. AYON only rewrites the output folder, so the
format stays under the artist's control - which is why it is worth
validating before a render starts.

This module is pure Python on purpose: no AYON or After Effects imports,
so every rule can be unit tested without launching After Effects.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator, Mapping

#: Frame padding assumed when a preset does not configure it.
DEFAULT_PADDING = 5

#: Extension(s) of each Output Module format. The settings describe a
#: preset by format and file name only; the extension follows from the
#: format, so it is not repeated in every preset.
FORMAT_EXTENSIONS = {
    "aiff": ("aif", "aiff"),
    "avi": ("avi",),
    "bmp sequence": ("bmp",),
    "cineon sequence": ("cin",),
    "dpx sequence": ("dpx",),
    "dpx/cineon sequence": ("dpx", "cin"),
    "exr": ("exr",),
    "exr sequence": ("exr",),
    "filmstrip": ("flm",),
    "flc": ("flc",),
    "h.264": ("mp4",),
    "h264": ("mp4",),
    "mp4": ("mp4",),
    "iff sequence": ("iff",),
    "jpeg sequence": ("jpg", "jpeg"),
    "jpeg": ("jpg", "jpeg"),
    "mp3": ("mp3",),
    "openexr": ("exr",),
    "openexr sequence": ("exr",),
    "png sequence": ("png",),
    "png": ("png",),
    "photoshop": ("psd",),
    "photoshop sequence": ("psd",),
    "quicktime": ("mov",),
    "mov": ("mov",),
    "rla sequence": ("rla",),
    "radiance sequence": ("hdr", "pic"),
    "sgi sequence": ("sgi",),
    "targa sequence": ("tga",),
    "targa": ("tga",),
    "tiff sequence": ("tif", "tiff"),
    "tiff": ("tif", "tiff"),
    "tif sequence": ("tif", "tiff"),
    "wav": ("wav",),
}

#: Formats After Effects cannot set from a script: the format dropdown
#: offers them, but there is no scripting call to change the format and a
#: default installation has no Output Module template for them. A studio
#: that saves such a template can still apply it, so this only drives the
#: message, not the template lookup.
MANUAL_FORMATS = frozenset({
    "openexr",
    "openexr sequence",
    "exr sequence",
    "dpx/cineon sequence",
    "jpeg sequence",
    "targa sequence",
    "radiance sequence",
    "sgi sequence",
    "rla sequence",
    "iff sequence",
    "bmp sequence",
    "flc",
    "filmstrip",
    "wav",
    "mp3",
})

#: Placeholder replaced with the product name in a file name pattern.
PRODUCT_NAME_TOKEN = "{product_name}"

#: AE writes frame numbers with square brackets, e.g. "comp_[#####].exr".
#: A printf pattern such as "comp_%05d.exr" is not a valid AE output name.
_SEQUENCE_TOKEN_RE = re.compile(r"\[(?P<hashes>#+)\]")

#: Digits AE appends after the extension when the name has no frame token,
#: e.g. "comp.exr00835".
_FRAME_SUFFIX_RE = re.compile(r"\d+$")

#: Marker the frame token is replaced with before comparing names.
_FRAME_MARKER = "{frame}"

#: Character AE adds to a queued item after publishing (PUBLISH_ICON).
_PUBLISH_ICON = "\u2117"


@dataclass(frozen=True)
class OutputName:
    """Parsed Output Module file name."""

    name: str
    stem: str
    ext: str
    padding: int | None


@dataclass(frozen=True)
class OutputProblem:
    """Single validation problem with a stable key."""

    key: str
    message: str
    fields: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RepairPlan:
    """Writes the Repair action can perform, and what it must leave alone.

    A write is a dict with `index`, `file_name`, `extension` and `codec`;
    the extension is what the alignment matches an Output Module template
    against.
    """

    writes: tuple[dict[str, Any], ...] = ()
    notes: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        """Whether the plan has anything to write."""
        return bool(self.writes)


def needs_manual_format(value: Any) -> bool:
    """Whether the format can only be set by hand in After Effects.

    Args:
        value: Format name.

    Returns:
        True for formats without a default Output Module template.
    """
    return _text(value) in MANUAL_FORMATS


def manual_format_message(index: int, expected: Any, actual: Any = "") -> str:
    """Return the message asking the artist to switch the format by hand.

    Args:
        index: Output Module index.
        expected: Format the profile expects.
        actual: Format the Output Module currently uses, empty if unknown.

    Returns:
        Message used by validation, Repair and instance creation.
    """
    used = "'{}'".format(actual) if actual else "another format"
    return (
        "Output Module {} uses {}, expected '{}'. After Effects cannot "
        "change the format from a script due to API limitations, so "
        "switch the Output Module to '{}' manually.".format(
            index, used, expected, expected
        )
    )


def format_extensions(value: Any) -> tuple[str, ...]:
    """Return the extensions a format writes.

    Args:
        value: Format name, e.g. 'OpenEXR Sequence'.

    Returns:
        Extensions without the dot, empty for an unknown format.
    """
    return FORMAT_EXTENSIONS.get(_text(value), ())


def same_format(left: Any, right: Any) -> bool:
    """Whether two format names write the same file type.

    Labels differ between studios and After Effects ('EXR Sequence' vs
    'OpenEXR Sequence'), so the extensions are the identity.

    Args:
        left: First format name.
        right: Second format name.

    Returns:
        True when both names write the same extensions.
    """
    if _text(left) == _text(right):
        return True
    left_extensions = format_extensions(left)
    right_extensions = format_extensions(right)
    return bool(left_extensions and left_extensions == right_extensions)


def parse_output_name(value: Any) -> OutputName:
    """Parse an Output Module file name.

    Args:
        value: File name, `file://` URL or absolute path.

    Returns:
        Parsed name. `padding` is the number of `#` characters of the
        frame token, or `None` when the name has no frame token.
    """
    name = _basename(value)
    token = _SEQUENCE_TOKEN_RE.search(name)
    padding = len(token.group("hashes")) if token else None

    stem_part, separator, ext = name.rpartition(".")
    if not separator or not ext.isalnum():
        stem_part, ext = name, ""

    return OutputName(
        name=name,
        stem=_SEQUENCE_TOKEN_RE.sub(_FRAME_MARKER, stem_part).casefold(),
        ext=ext.casefold(),
        padding=padding,
    )


def describe_presets(presets: Iterable[Any]) -> str:
    """Return a human readable list of allowed presets.

    Args:
        presets: Preset models or dictionaries.

    Returns:
        Comma separated description, used in error messages.
    """
    labels = []
    for preset in presets:
        # Labels are shown to the artist, keep them as written
        label = (
            str(_get(preset, "label", "") or "").strip()
            or str(_get(preset, "format", "") or "").strip()
        )
        if not label:
            continue

        extensions = [
            str(ext).strip().lstrip(".").casefold()
            for ext in (_get(preset, "extensions", None) or [])
            if str(ext).strip()
        ]
        details = []
        codec = _text(_get(preset, "codec", ""))
        if codec:
            details.append(codec)
        details.extend("." + ext for ext in extensions)
        if details:
            label = "{} ({})".format(label, ", ".join(details))
        labels.append(label)

    return "; ".join(labels) or "no presets configured"


def match_preset(
    module: Any,
    presets: Iterable[Mapping[str, Any]],
    actual: OutputName,
) -> Mapping[str, Any] | None:
    """Return the preset an Output Module belongs to.

    A preset is matched by format and codec. When the host could not
    report the format (older extension), the extension is used as a last
    resort.

    Args:
        module: Output Module record, dictionary or model.
        presets: Normalized presets.
        actual: Parsed output file name.

    Returns:
        Matching preset, or `None` when the module is not allowed.
    """
    return next(_matching_presets(module, presets, actual), None)


def _matching_presets(
    module: Any,
    presets: Iterable[Mapping[str, Any]],
    actual: OutputName,
) -> Iterator[Mapping[str, Any]]:
    """Yield matching presets by format, then by extension."""
    presets = list(presets)
    module_format = _get(module, "format", "")
    module_codec = _text(_get(module, "codec", ""))

    for preset in presets:
        if preset["format"] and not same_format(
                preset["format_name"], module_format):
            continue
        if preset["codec"] and preset["codec"] != module_codec:
            continue
        yield preset

    if not module_format:
        for preset in presets:
            if actual.ext and actual.ext in preset["extensions"]:
                yield preset


def validate_output_modules(
    product_name: str,
    modules: Iterable[Any],
    presets: Iterable[Any],
) -> list[OutputProblem]:
    """Check every Output Module against all matching allowed presets.

    An Output Module is valid if any matching preset passes every rule.
    If none passes, report the first matching preset's problems.

    Args:
        product_name: Product name of the instance, used for the name
            check.
        modules: Output Module records from the host, or dictionaries
            with only `file_name` and `index` as a fallback.
        presets: Allowed presets from project settings.

    Returns:
        Problems in detection order. An empty list means the Output
        Modules are valid.
    """
    normalized_presets = [
        _normalize_preset(preset) for preset in presets or []
    ]
    modules = list(modules or [])

    if not modules:
        return [
            OutputProblem(
                key="missing",
                message=(
                    "No Render Queue Output Module was found. Add the "
                    "composition to the Render Queue and refresh the "
                    "publisher."
                ),
            )
        ]

    allowed = describe_presets(normalized_presets)
    problems: list[OutputProblem] = []
    for module in modules:
        problems.extend(
            _validate_module(
                product_name, module, normalized_presets, allowed
            )
        )
    return problems


def preset_name(
    product_name: str,
    preset: Any,
    module: Any = None,
    prefer_preset_format: bool = False,
) -> str:
    """Build the file name a preset asks for, without matching the module.

    A profile decides the file name pattern up front, so the current format
    must not skip it: the configured pattern wins. The current extension is
    kept when the Output Module already has one, because After Effects does
    not allow a script to change the format; the preset's format extension
    is used only when there is no current extension to preserve.

    Args:
        product_name: Product name of the instance.
        preset: Preset or profile output settings.
        module: Output Module record, used to keep the current extension.

    Returns:
        File name with the frame token and padding the preset asks for.
    """
    normalized = _normalize_preset(preset)
    actual = parse_output_name(_get(module, "file_name", "") or "")
    return _name_from_pattern(
        product_name,
        normalized,
        _extension_for(
            normalized, module, actual, prefer_preset_format
        ),
    )


def build_repair(
    product_name: str,
    modules: Iterable[Any],
    presets: Iterable[Any],
) -> RepairPlan:
    """Plan the Output Module writes needed to fix the reported problems.

    Only modules that fail validation are written, so Repair never touches
    an Output Module the artist already set up correctly. The format and
    codec are aligned by applying an Output Module template that writes
    them, because After Effects has no scripting call to set them
    directly; the file name is aligned in the same write.

    Args:
        product_name: Product name of the instance.
        modules: Output Module records from the host.
        presets: Allowed presets from project settings.

    Returns:
        Writes to perform and notes for whatever Repair cannot do.
    """
    normalized_presets = [
        _normalize_preset(preset) for preset in presets or []
    ]
    modules = list(modules or [])
    if not modules:
        return RepairPlan()

    if not normalized_presets:
        return RepairPlan(
            notes=(
                "No output presets are configured, so the Output Module "
                "cannot be repaired automatically.",
            )
        )

    allowed = describe_presets(normalized_presets)
    writes: list[dict[str, Any]] = []
    notes: list[str] = []
    for module in modules:
        index = _get(module, "index", 1) or 1
        problems = _validate_module(
            product_name, module, normalized_presets, allowed
        )
        if not problems:
            continue

        actual = parse_output_name(_get(module, "file_name", "") or "")
        preset = (
            match_preset(module, normalized_presets, actual)
            or normalized_presets[0]
        )

        if needs_manual_format(preset["format_name"]) and any(
            problem.key in ("format", "not_allowed", "manual")
            for problem in problems
        ):
            notes.append(
                manual_format_message(
                    index,
                    preset["format_name"],
                    _get(module, "format", ""),
                )
            )
            continue

        notes.extend(_repair_notes(index, preset, problems))
        write, note = _plan_name(
            product_name, index, preset, actual, module
        )
        writes.append(write)
        if note:
            notes.append(note)

    return RepairPlan(writes=tuple(writes), notes=tuple(notes))


def _repair_notes(
    index: int,
    preset: Mapping[str, Any],
    problems: Iterable[Any],
) -> list[str]:
    """Explain the problems Repair must write through a template.

    Args:
        index: Output Module index.
        preset: Preset the write targets.
        problems: Problems found for the module.

    Returns:
        Notes for format and codec problems, empty when there are none.
    """
    if not any(
        problem.key in ("not_allowed", "format", "codec")
        for problem in problems
    ):
        return []
    label = preset["label"] or preset["format"] or "preset"
    return [
        "Output Module {}: format or codec does not match '{}'; Repair "
        "applies an Output Module template that writes it.".format(
            index, label
        )
    ]


def _validate_module(
    product_name: str,
    module: Any,
    presets: list[Mapping[str, Any]],
    allowed: str,
) -> list[OutputProblem]:
    """Check one Output Module record.

    Args:
        product_name: Product name of the instance.
        module: Output Module record.
        presets: Normalized presets.
        allowed: Human readable list of allowed presets.

    Returns:
        Problems found for this Output Module.
    """
    index = _get(module, "index", 1) or 1
    raw_name = _get(module, "file_name", "") or ""
    if not raw_name:
        return [
            OutputProblem(
                key="missing_name",
                message=(
                    "Output Module {} has no output file name set.".format(
                        index
                    )
                ),
                fields={"index": index},
            )
        ]

    actual = parse_output_name(raw_name)
    first_problems = None
    for preset in _matching_presets(module, presets, actual):
        problems = _validate_preset(product_name, module, preset, actual)
        if not problems:
            return []
        if first_problems is None:
            first_problems = problems

    if first_problems is None:
        module_format = _get(module, "format", "")
        if len(presets) == 1 and needs_manual_format(
                presets[0]["format_name"]):
            return [
                OutputProblem(
                    key="manual",
                    message=manual_format_message(
                        index, presets[0]["format_name"], module_format
                    ),
                    fields={
                        "index": index,
                        "actual": module_format,
                        "expected": presets[0]["format_name"],
                        "allowed": allowed,
                    },
                )
            ]
        configured = (
            module_format or actual.ext or "unknown"
        )
        codec = _get(module, "codec", "")
        if codec:
            configured = "{} / {}".format(configured, codec)
        return [
            OutputProblem(
                key="not_allowed",
                message=(
                    "Output Module {} uses '{}', which is not an allowed "
                    "output preset. Allowed: {}.".format(
                        index, configured, allowed
                    )
                ),
                fields={
                    "index": index,
                    "actual": configured,
                    "allowed": allowed,
                },
            )
        ]
    return first_problems


def _validate_preset(
    product_name: str,
    module: Any,
    preset: Mapping[str, Any],
    actual: OutputName,
) -> list[OutputProblem]:
    """Check all rules for one matching preset."""
    index = _get(module, "index", 1) or 1
    label = (
        preset["label"] or preset["format"] or "preset"
    )
    problems: list[OutputProblem] = []

    extensions = preset["extensions"]
    real_extension = _real_extension(preset, actual)
    appended = bool(real_extension) and real_extension != actual.ext
    if appended:
        # AE puts the frame number after the extension when the name has no
        # token, so report that instead of calling '.exr00835' a bad
        # extension - the missing token is what the artist can fix.
        problems.append(
            OutputProblem(
                key="appended",
                message=(
                    "Output Module {} wrote '{}': After Effects put the "
                    "frame number after the extension because the file "
                    "name has no [#####] frame token.".format(
                        index, actual.name
                    )
                ),
                fields={"index": index, "actual": actual.name},
            )
        )
    elif extensions and actual.ext not in extensions:
        problems.append(
            OutputProblem(
                key="extension",
                message=(
                    "Output Module {} writes '.{}', but '{}' allows "
                    "{}.".format(
                        index,
                        actual.ext,
                        label,
                        ", ".join("." + ext for ext in extensions),
                    )
                ),
                fields={
                    "index": index,
                    "actual": "." + actual.ext if actual.ext else "",
                    "expected": ", ".join(
                        "." + ext for ext in extensions
                    ),
                },
            )
        )

    frame_problem = False
    if preset["sequence"]:
        if actual.padding is None:
            frame_problem = True
            if not appended:
                problems.append(
                    OutputProblem(
                        key="sequence",
                        message=(
                            "Output Module {} is a frame sequence, but '{}' "
                            "has no [#####] frame token.".format(
                                index, actual.name
                            )
                        ),
                        fields={"index": index, "actual": actual.name},
                    )
                )
        elif actual.padding != preset["padding"]:
            frame_problem = True
            problems.append(
                OutputProblem(
                    key="padding",
                    message=(
                        "Output Module {} uses {} digit(s) for the frame "
                        "number, expected {}.".format(
                            index, actual.padding, preset["padding"]
                        )
                    ),
                    fields={
                        "index": index,
                        "actual": str(actual.padding),
                        "expected": str(preset["padding"]),
                    },
                )
            )
    elif actual.padding is not None:
        frame_problem = True
        problems.append(
            OutputProblem(
                key="single_file",
                message=(
                    "Output Module {} writes a frame sequence, but '{}' "
                    "is a single file preset.".format(index, label)
                ),
                fields={"index": index, "actual": actual.name},
            )
        )

    expected_name = preset["name_pattern"]
    if expected_name and not frame_problem:
        # Build the name the preset asks for with the same helper naming
        # uses, so a sequence preset without a token in its pattern and a
        # product name with dots are both compared correctly.
        expected_display = _name_from_pattern(
            product_name, preset, actual.ext
        )
        expected = parse_output_name(expected_display)
        if actual.stem != expected.stem:
            problems.append(
                OutputProblem(
                    key="name",
                    message=(
                        "Output Module {} writes '{}', expected "
                        "'{}'.".format(
                            index, actual.name, expected_display
                        )
                    ),
                    fields={
                        "index": index,
                        "actual": actual.name,
                        "expected": expected_display,
                    },
                )
            )

    module_format = _get(module, "format", "")
    if preset["format"] and module_format:
        if not same_format(preset["format_name"], module_format):
            problems.append(
                OutputProblem(
                    key="format",
                    message=(
                        "Output Module {} uses format '{}', expected "
                        "'{}'.".format(
                            index,
                            _get(module, "format"),
                            preset["format"],
                        )
                    ),
                    fields={
                        "index": index,
                        "actual": module_format,
                        "expected": preset["format_name"],
                    },
                )
            )

    if preset["codec"] and _get(module, "codec", ""):
        if _text(_get(module, "codec")) != preset["codec"]:
            problems.append(
                OutputProblem(
                    key="codec",
                    message=(
                        "Output Module {} uses codec '{}', expected "
                        "'{}'.".format(
                            index,
                            _get(module, "codec"),
                            preset["codec"],
                        )
                    ),
                    fields={
                        "index": index,
                        "actual": _get(module, "codec"),
                        "expected": preset["codec"],
                    },
                )
            )

    return problems


def _plan_name(
    product_name: str,
    index: int,
    preset: Mapping[str, Any],
    actual: OutputName,
    module: Any = None,
) -> tuple[dict[str, Any], str]:
    """Build the file name to write for one Output Module.

    The current extension is kept when the preset allows it, because
    renaming '.mov' to '.mp4' would only move the failure from validation
    to extraction.

    Args:
        product_name: Product name of the instance.
        index: Output Module index.
        preset: Normalized preset to write towards.
        actual: Parsed current file name.

    Returns:
        The planned write and a note about what it cannot fix.
    """
    extension = _extension_for(
        preset, module, actual, prefer_preset_format=True
    )
    note = ""
    if preset["extensions"] and extension not in preset["extensions"]:
        current = "." + extension if extension else "no extension"
        note = (
            "Output Module {} is left with {}, which the preset does not "
            "list ({}). Fix the format, so the extension follows it.".format(
                index,
                current,
                ", ".join("." + ext for ext in preset["extensions"]),
            )
        )

    file_name = _name_from_pattern(product_name, preset, extension)
    write = {
        "index": index,
        "file_name": file_name,
        "extension": extension,
        "codec": preset.get("codec_name") or "",
    }
    return write, note


def _extension_for(
    preset: Mapping[str, Any],
    module: Any,
    actual: OutputName,
    prefer_preset_format: bool = False,
) -> str:
    """Return the extension the Output Module format writes.

    The format decides what After Effects actually writes, so it is
    mapped to its extension first: an H.264 module always writes '.mp4',
    even when the current file name still says '.mov'. Repair prefers the
    preset format, because the alignment step applies it. Unknown formats
    fall back to the current extension, then the pattern and the preset
    extension.

    Args:
        preset: Normalized preset.
        module: Output Module record with the current format.
        actual: Parsed current file name.
        prefer_preset_format (bool): Use the preset format before the
            current Output Module format.

    Returns:
        Extension without the dot, empty when none applies.
    """
    format_name = ""
    if prefer_preset_format:
        format_name = preset.get("format_name") or ""
    if not format_name:
        format_name = _get(module, "format", "")
    mapped = format_extensions(format_name)
    if mapped:
        return mapped[0]

    _, pattern_extension = _split_name(preset["name_pattern"])
    extension = _real_extension(preset, actual) or pattern_extension
    if not extension and preset["extensions"]:
        extension = preset["extensions"][0]
    return extension


def _name_from_pattern(
    product_name: str,
    preset: Mapping[str, Any],
    extension: str,
) -> str:
    """Build a file name from the preset's pattern.

    Args:
        product_name: Product name of the instance.
        preset: Normalized preset.
        extension: Extension to append, without the dot.

    Returns:
        File name with the product name and, for sequence presets, the
        frame token with the configured padding.
    """
    pattern = str(preset["name_pattern"] or PRODUCT_NAME_TOKEN)
    stem, pattern_extension = _split_name(pattern)
    stem = stem.replace(PRODUCT_NAME_TOKEN, product_name or "")

    if preset["sequence"]:
        hashes = "#" * preset["padding"]
        if _SEQUENCE_TOKEN_RE.search(stem):
            stem = _SEQUENCE_TOKEN_RE.sub("[" + hashes + "]", stem)
        else:
            stem = "{}_[{}]".format(stem, hashes)
    elif _SEQUENCE_TOKEN_RE.search(stem):
        # A token in a single file preset is a configuration mistake. The
        # sequence flag wins, otherwise the name it produces is rejected by
        # the preset itself and Repair could never converge.
        stem = _SEQUENCE_TOKEN_RE.sub("", stem).rstrip("_-.")

    extension = extension or pattern_extension
    return stem + ("." + extension if extension else "")


def _real_extension(
    preset: Mapping[str, Any],
    actual: OutputName,
) -> str:
    """Return the extension without the frame number AE appended to it.

    A file name without a `[#####]` token gets the frame number after the
    extension, `comp.exr00835`, so the parsed extension carries it. Only
    strip it when the preset names the extension: a plain '.mp4' must never
    be shortened to '.mp'.

    Args:
        preset: Normalized preset.
        actual: Parsed current file name.

    Returns:
        Extension to write, without the dot.
    """
    extension = actual.ext
    if not extension or not preset["extensions"]:
        return extension

    if extension in preset["extensions"]:
        return extension

    stripped = _FRAME_SUFFIX_RE.sub("", extension)
    if stripped and stripped in preset["extensions"]:
        return stripped

    return extension


def _split_name(text: Any) -> tuple[str, str]:
    """Split a file name into stem and extension, keeping the case.

    Args:
        text: File name.

    Returns:
        Stem and extension without the dot, empty when there is none.
    """
    name = str(text or "").strip()
    stem, separator, extension = name.rpartition(".")
    if not separator or not extension.isalnum():
        return name, ""
    return stem, extension


def _normalize_preset(preset: Any) -> dict[str, Any]:
    """Return a preset as a dictionary with defaults filled in.

    The extensions follow from the format when the preset does not list
    them, so the settings do not repeat what After Effects implies.

    Args:
        preset: Preset model or dictionary from project settings.

    Returns:
        Normalized preset.
    """
    format_name = str(_get(preset, "format", "") or "").strip()
    extensions = [
        str(ext).strip().lstrip(".").casefold()
        for ext in (_get(preset, "extensions", None) or [])
        if str(ext).strip()
    ]
    if not extensions:
        extensions = list(format_extensions(format_name))

    padding = _get(preset, "padding", DEFAULT_PADDING)
    try:
        padding = int(padding)
    except (TypeError, ValueError):
        padding = DEFAULT_PADDING

    return {
        "label": str(_get(preset, "label", "") or "").strip(),
        "format": _text(format_name),
        "format_name": format_name,
        "codec_name": str(_get(preset, "codec", "") or "").strip(),
        "codec": _text(_get(preset, "codec", "")),
        "name_pattern": str(_get(preset, "name_pattern", "") or ""),
        "extensions": extensions,
        "sequence": bool(_get(preset, "sequence", False)),
        "padding": max(padding, 1),
    }


def _basename(value: Any) -> str:
    """Return the decoded file name of an Output Module path or URL.

    Args:
        value: File name, `file://` URL or absolute path.

    Returns:
        File name without folders, publish marker or surrounding spaces.
    """
    text = urllib.parse.unquote(str(value or "")).replace("\\", "/")
    for prefix in ("file:///", "file://"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break

    name = text.rsplit("/", 1)[-1]
    return name.replace(_PUBLISH_ICON, "").strip()


def _get(value: Any, key: str, default: Any = None) -> Any:
    """Read `key` from a mapping or an object.

    Args:
        value: Dictionary or model.
        key: Field name.
        default: Value returned when the field is missing.

    Returns:
        Field value or `default`.
    """
    if isinstance(value, Mapping):
        return value.get(key, default)
    return getattr(value, key, default)


def _text(value: Any) -> str:
    """Return a trimmed, case folded string.

    Args:
        value: Any value.

    Returns:
        Normalized string.
    """
    return str(value or "").strip().casefold()
