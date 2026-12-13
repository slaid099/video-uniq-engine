"""Graph builders for the external-video overlay effect.

The planner resolves one draw and one loop policy; this module turns those
values into the ordered FFmpeg filter graph and the typed asset input. The
split keeps both modules inside the repository file-length budget.
"""

from __future__ import annotations

from typing import Literal

from video_uniq_engine.effects.config import AssetRecord
from video_uniq_engine.effects.plan import EffectContext, input_geometry
from video_uniq_engine.schemas.effect.compositing_models import OverlayDraw, OverlayLoop
from video_uniq_engine.schemas.effect.compositing_params import OverlayParams
from video_uniq_engine.schemas.effect.models import AssetInput
from video_uniq_engine.schemas.qc.models import Geometry
from video_uniq_engine.utils.ffmpeg import pix_fmt_has_alpha
from video_uniq_engine.utils.geometry import even_dimension, even_size

__all__ = ["build_overlay_graph", "overlay_target_size"]

_FULL_COVER_POSITIONS = frozenset({"full", "top", "bottom"})


def build_overlay_graph(
    context: EffectContext,
    params: OverlayParams,
    draw: OverlayDraw,
    asset: AssetRecord,
    geometry: Geometry,
    loop: OverlayLoop,
) -> tuple[str, tuple[AssetInput, ...]]:
    """Build the multi-input filter graph and its typed asset input."""
    target_w, target_h, crop_h, crop_y = overlay_target_size(params, draw, geometry)
    chain = _asset_chain(params, draw, asset, target_w, target_h, crop_h, crop_y)
    effective = asset.duration / draw.speed if draw.speed > 0 else asset.duration
    asset_graph = _loop_graph(chain, loop, context.input_duration, draw.reverse, effective)
    main_label, main_graph = _main_prefix(context, geometry)
    x_expr, y_expr = _coords(params.overlay_position, draw)
    if draw.blend == "normal":
        merge = f"{main_label}[ov]overlay={x_expr}:{y_expr}:eof_action=pass[vout2]"
    else:
        merge = _blend_merge(
            main_label,
            target_w,
            target_h,
            crop_h,
            crop_y,
            draw.blend,
            x_expr,
            y_expr,
        )
    graph = f"{main_graph};{asset_graph};{merge}" if main_graph else f"{asset_graph};{merge}"
    input_loop: Literal["none", "stream"] = "stream" if loop.mode == "stream" else "none"
    asset_input = AssetInput(
        path=asset.path,
        input_index=1,
        loop=input_loop,
        trim=loop.trim,
    )
    return graph, (asset_input,)


def _main_prefix(context: EffectContext, geometry: Geometry) -> tuple[str, str | None]:
    """Return the main label, cropping an odd frame to the even output size."""
    current = input_geometry(context)
    if (current.width, current.height) == (geometry.width, geometry.height):
        return "[vin]", None
    return "[main]", f"[vin]crop={geometry.width}:{geometry.height}[main]"


def overlay_target_size(
    params: OverlayParams,
    draw: OverlayDraw,
    geometry: Geometry,
) -> tuple[int, int, int, int]:
    """Return target width/height and the top/bottom crop window.

    The planner also uses this geometry to budget the reverse-frame buffer.
    """
    scale = max(1.0, draw.scale) if params.overlay_position in _FULL_COVER_POSITIONS else draw.scale
    factor = 0.7 if params.overlay_position == "center" else 1.0
    target_w, target_h = even_size(
        max(2, int(geometry.width * scale * factor)),
        max(2, int(geometry.height * scale * factor)),
    )
    if params.overlay_position == "top":
        return target_w, target_h, even_dimension(target_h // 2), 0
    if params.overlay_position == "bottom":
        crop_h = even_dimension(target_h // 2)
        return target_w, target_h, crop_h, target_h - crop_h
    return target_w, target_h, target_h, 0


def _asset_chain(
    params: OverlayParams,
    draw: OverlayDraw,
    asset: AssetRecord,
    target_w: int,
    target_h: int,
    crop_h: int,
    crop_y: int,
) -> str:
    """Return the ordered overlay filter chain without input/output labels."""
    steps: list[str] = []
    steps.extend(_rotation(draw.rotation))
    if draw.hflip:
        steps.append("hflip")
    if draw.vflip:
        steps.append("vflip")
    if params.overlay_chromakey_enabled and not pix_fmt_has_alpha(asset.pix_fmt):
        steps.append(
            f"chromakey=color={params.overlay_chromakey_color}:"
            f"similarity={params.overlay_chromakey_similarity:.6f}"
        )
    if draw.hue is not None:
        steps.append(f"hue=h={draw.hue:.6f}")
    steps.append(f"scale={target_w}:{target_h}:flags=bicubic")
    steps.append("setsar=1")
    if crop_h != target_h:
        steps.append(f"crop={target_w}:{crop_h}:0:{crop_y}")
    steps.append("format=yuva420p")
    if draw.opacity < 1.0:
        steps.append(f"colorchannelmixer=aa={draw.opacity:.6f}")
    if abs(draw.speed - 1.0) > 0.01:
        steps.append(f"setpts=PTS/{draw.speed:.6f}")
    return ",".join(steps)


def _rotation(angle: int) -> list[str]:
    """Map a donor rotation angle to transpose filters."""
    if angle == 90:
        return ["transpose=1"]
    if angle == 180:
        return ["transpose=1", "transpose=1"]
    if angle == 270:
        return ["transpose=2"]
    return []


def _loop_graph(
    chain: str,
    loop: OverlayLoop,
    duration: float,
    reverse_first: bool,
    effective: float,
) -> str:
    """Wrap the overlay chain in its bounded loop policy, ending in ``[ov]``."""
    if loop.mode == "ping_pong":
        return _ping_pong(chain, loop.segments, duration, reverse_first, effective)
    trim = loop.trim if loop.trim is not None else duration
    if loop.reverse:
        window = min(effective, trim)
        start = max(0.0, effective - window)
        return (
            f"[1:v]{chain},trim=start={start:.6f}:duration={window:.6f},"
            f"setpts=PTS-STARTPTS,reverse,setpts=PTS-STARTPTS[ov]"
        )
    return f"[1:v]{chain},trim=duration={trim:.6f},setpts=PTS-STARTPTS[ov]"


def _ping_pong(
    chain: str,
    segments: int,
    duration: float,
    reverse_first: bool,
    effective: float,
) -> str:
    """Build a bounded forward/reverse cycle graph for at most eight cycles.

    Every cycle covers the whole effective asset duration, so the forward and
    reverse segments meet at the same source frame. The concat is then trimmed
    to the main duration, matching the donor ``_apply_ping_pong`` semantics.
    """
    if segments < 2:
        return f"[1:v]{chain},trim=duration={duration:.6f},setpts=PTS-STARTPTS[ov]"
    outputs = "".join(f"[cyc{index}]" for index in range(segments))
    parts = [f"[1:v]{chain},split={segments}{outputs}"]
    for index in range(segments):
        reversed_segment = (index % 2 == 1) != reverse_first
        if reversed_segment:
            parts.append(
                f"[cyc{index}]trim=duration={effective:.6f},"
                f"setpts=PTS-STARTPTS,reverse,setpts=PTS-STARTPTS[seg{index}]"
            )
        else:
            parts.append(
                f"[cyc{index}]trim=duration={effective:.6f},setpts=PTS-STARTPTS[seg{index}]"
            )
    segments_in = "".join(f"[seg{index}]" for index in range(segments))
    parts.append(
        f"{segments_in}concat=n={segments}:v=1:a=0,"
        f"trim=duration={duration:.6f},setpts=PTS-STARTPTS[ov]"
    )
    return ";".join(parts)


def _coords(position: str, draw: OverlayDraw) -> tuple[str, str]:
    """Return the donor overlay x/y expressions for one position."""
    if position == "center":
        return "(main_w-overlay_w)/2", "(main_h-overlay_h)/2"
    if position == "bottom":
        return "0", "main_h-overlay_h"
    if position == "random_offset":
        x = f"(main_w-overlay_w)/2+{draw.offset_x:.6f}*(main_w-overlay_w)"
        y = f"(main_h-overlay_h)/2+{draw.offset_y:.6f}*(main_h-overlay_h)"
        return x, y
    return "0", "0"


def _blend_merge(
    main_label: str,
    target_w: int,
    target_h: int,
    crop_h: int,
    crop_y: int,
    mode: str,
    x_expr: str,
    y_expr: str,
) -> str:
    """Build the donor alpha-masked blend merge ending in ``[vout2]``."""
    crop = f",crop={target_w}:{crop_h}:0:{crop_y}" if crop_h != target_h else ""
    return (
        f"{main_label}split=2[blendbg][blendfg];"
        f"[blendfg]scale={target_w}:{target_h},setsar=1{crop},format=yuva444p[blendmain];"
        "[ov]split=2[blendov][blendmask];"
        "[blendov]format=yuva444p[blendfgv];"
        "[blendmask]format=yuva420p,alphaextract[blendalpha];"
        f"[blendmain][blendfgv]blend=all_mode={mode}[blended];"
        "[blended][blendalpha]alphamerge[blendeda];"
        f"[blendbg][blendeda]overlay={x_expr}:{y_expr}:eof_action=pass[vout2]"
    )
