"""Golden resolution classes for approved profiles and channel examples."""

from __future__ import annotations

__all__ = ["CHANNEL_RESOLUTION_CLASS_GOLDENS", "PROFILE_RESOLUTION_CLASS_GOLDENS"]

PROFILE_RESOLUTION_CLASS_GOLDENS: dict[str, str] = {
    "calib/audio-3": "hd_720x1280",
    "calib/audio-chorus-71": "full_hd_1080x1920",
    "calib/audio-chorus-flanger-compression-modulation-quiet-bed-78": "full_hd_1080x1920",
    "calib/audio-compression-73": "full_hd_1080x1920",
    "calib/audio-eq-tilt-75": "hd_720x1280",
    "calib/audio-flanger-72": "hd_720x1280",
    "calib/audio-midrange-echo-13": "full_hd_1080x1920",
    "calib/audio-modulation-34": "full_hd_1080x1920",
    "calib/audio-modulation-quiet-bed-74": "full_hd_1080x1920",
    "calib/audio-quiet-bed-51": "full_hd_1080x1920",
    "calib/audio-rate-64": "full_hd_1080x1920",
    "calib/audio-room-reverb-77": "full_hd_1080x1920",
    "calib/audio-stereo-expand-76": "full_hd_1080x1920",
    "calib/cascade-all-no-edge-27": "full_hd_1080x1920",
    "calib/color-1": "full_hd_1080x1920",
    "calib/color-grade-56": "full_hd_1080x1920",
    "calib/color-grain-28": "full_hd_1080x1920",
    "calib/color-grain-audio-2": "full_hd_1080x1920",
    "calib/combo-cascade-audio-chorus": "hd_720x1280",
    "calib/combo-cascade-audio-chorus-flanger-compression-modulation-quiet-bed": ("hd_720x1280"),
    "calib/combo-cascade-audio-compression": "full_hd_1080x1920",
    "calib/combo-cascade-audio-eq-tilt": "hd_720x1280",
    "calib/combo-cascade-audio-flanger": "full_hd_1080x1920",
    "calib/combo-cascade-audio-modulation": "full_hd_1080x1920",
    "calib/combo-cascade-audio-modulation-quiet-bed": "full_hd_1080x1920",
    "calib/combo-cascade-audio-quiet-bed": "full_hd_1080x1920",
    "calib/combo-cascade-audio-room-reverb": "full_hd_1080x1920",
    "calib/combo-cascade-audio-stereo-expand": "full_hd_1080x1920",
    "calib/encoding-10": "full_hd_1080x1920",
    "calib/frame-repeat-6": "hd_720x1280",
    "calib/grain-8": "full_hd_1080x1920",
    "calib/microgeometry-15": "hd_720x1280",
    "calib/microgeometry-encoding-28": "full_hd_1080x1920",
    "calib/overlay-max-61": "hd_720x1280",
    "calib/overlay-max-82": "full_hd_1080x1920",
    "calib/pip-composite-38": "full_hd_1080x1920",
    "calib/rotate-18": "full_hd_1080x1920",
    "calib/rotation-wobble-31": "full_hd_1080x1920",
    "calib/segment-speed-9": "full_hd_1080x1920",
    "calib/speed-3": "full_hd_1080x1920",
}

CHANNEL_RESOLUTION_CLASS_GOLDENS: dict[str, str] = {
    "alpha": "full_hd_1080x1920",
    "beta": "hd_720x1280",
    "gamma": "hd_720x1280",
    "studio-a": "full_hd_1080x1920",
    "nightly-7": "hd_720x1280",
}
