# v0.5.0 video album

- Review clip: `voice/53_02_04` (tune), format 1080x1920, 24 fps, 5.184 s, audio stream present.
- Source: `calibration/reports/v0.5.0/probe-video.json`; cases: `calibration/cases/v0.5.0/video-album.json`.
- Selection: 8 video candidates in the probe, top 3 distinct recipes by video_broken, both_broken, case_id.
- Sweep: ok=True, runs=3, successes=3, failures=0, contact sheets 0.
- Size gate: S=3782355 B, M=50000000 B, L=min(M,2S)=7564710 B; every render is strictly below L.

| Case | Effects | Frame | Actual bytes | Actual/S | Actual/L | cap_hit | QC |
|---|---|---|---|---|---|---|---|
| probe-video-brightness | brightness | 1080x1920 | 3589375 | 0.949 | 0.474 | нет | passed |
| probe-video-cascade-all-with-approved | dct_perturb, pixel_perturb, ghost_composite, particles, frame_blend, frame_ghosting, gate_weave, camera_jitter, zoom_breathing, edge_detect, unsharp, curves, rotate, rotation_wobble, pip_composite | 1080x1920 | 7055464 | 1.865 | 0.933 | нет | passed |
| probe-video-cascade-approved-color | rotate, rotation_wobble, pip_composite, edge_detect, brightness, saturation, hue_saturation, curves, colorbalance_shadows, colorbalance_midtones, unsharp | 1080x1920 | 7021333 | 1.856 | 0.928 | нет | passed |

All renders passed integrity QC: black frames, freeze, flicker, crop, uniform frames, audio level.

## Album

Three real videos sent to Telegram, one batch per candidate. Message ids: 1948, 1949, 1950.

Captions include the case id, cascade and parameters (including rotate 4.0°, rotation_wobble 2.0° and self_blur 0.85 / zoom 1.3 / blur 50 where used), review clip, 1080x1920, verdict format «ок / перебор / херня», the upper-bound rule and that no effect enters slots without approval.

## Verdict

Status: `awaiting_verdict`. No verdict recorded yet; nothing invented, no admission or held-out started.

- «ок» accepts the shown values and sets the upper bound to them.
- «перебор» lowers the bound: the shown value and anything stronger are excluded.
- «херня» rejects the candidate or effect wholly.
- Smaller values down to the engine minimum remain allowed.

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.5.0/video-album.json --output-dir $OUT_ALBUM --split tune --video-id voice/53_02_04 --no-contact-sheets
```
