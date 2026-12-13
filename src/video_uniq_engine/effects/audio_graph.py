"""Assembly of one audio stage from donor-order filter fragments."""

from __future__ import annotations

from video_uniq_engine.effects.audio_noise import noise_graph_fragment
from video_uniq_engine.effects.audio_spectral import spectral_graph_fragment
from video_uniq_engine.schemas.effect.audio_models import AudioChain

__all__ = ["build_audio_graph"]


def build_audio_graph(
    chain: AudioChain,
    *,
    duration: float,
    sample_rate: int,
) -> str | None:
    """Return the ``[vin]``/``[ain]`` graph, or ``None`` when nothing applies."""
    if not (chain.pre_noise or chain.noise or chain.post_noise or chain.spectral):
        return None
    parts: list[str] = []
    last = "[ain]"
    if chain.pre_noise:
        parts.append(f"[ain]{','.join(chain.pre_noise)}[apre]")
        last = "[apre]"
    if chain.noise is not None:
        parts.append(noise_graph_fragment(_label(last), "an_mix", chain.noise))
        last = "[an_mix]"
    if chain.post_noise:
        parts.append(f"{last}{','.join(chain.post_noise)}[apost]")
        last = "[apost]"
    if chain.spectral is not None:
        parts.append(spectral_graph_fragment(_label(last), "asp_mix", chain.spectral))
        last = "[asp_mix]"
    tail = (
        f"{last}aresample={sample_rate},apad,atrim=duration={duration:.6f},"
        f"asetpts=PTS-STARTPTS[aout]"
    )
    body = ";".join((*parts, tail))
    return f"[vin]null[vout];{body}"


def _label(value: str) -> str:
    """Return a filter label without its brackets for fragment helpers."""
    return value[1:-1] if value.startswith("[") and value.endswith("]") else value
