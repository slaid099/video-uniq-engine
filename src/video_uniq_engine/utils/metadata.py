"""Shared output contract for stripping inherited media metadata."""

from __future__ import annotations

__all__ = ["metadata_strip_args"]


def metadata_strip_args(*, has_audio: bool) -> list[str]:
    """Return output arguments that remove every inherited metadata field.

    ``-map_metadata -1`` clears container metadata, ``-map_metadata:s -1``
    clears per-stream tags and ``-map_chapters -1`` drops chapters. The
    explicit zero rotation tag replaces an inherited display matrix after
    FFmpeg already autorotated the decoded frames. ``-fflags +bitexact`` (and
    the stream-level flags) suppresses volatile muxer and encoder fields such
    as the creation time and the library version, so the output carries no
    source tag and stays reproducible.
    """
    args = [
        "-map_metadata",
        "-1",
        "-map_metadata:s",
        "-1",
        "-map_chapters",
        "-1",
        "-metadata:s:v:0",
        "rotate=0",
        "-fflags",
        "+bitexact",
        "-flags:v",
        "+bitexact",
    ]
    if has_audio:
        args.extend(["-flags:a", "+bitexact"])
    return args
