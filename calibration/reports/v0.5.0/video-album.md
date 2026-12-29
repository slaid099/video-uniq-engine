# v0.5.0 video album

- Review clip: `voice/53_02_04` (tune), format 1080x1920, 24 fps, 5.184 s, audio stream present.
- Source: `calibration/reports/v0.5.0/probe-video.json`; cases: `calibration/cases/v0.5.0/video-album.json`.
- Round 1 selection: 8 video candidates in the probe, top 3 distinct recipes by video_broken, both_broken, case_id.
- Round 2: user-requested re-show after the verdicts, 2 new recipes on the same review clip; both approved.
- Sweep: ok=True, runs=2, successes=2, failures=0, contact sheets 0; two earlier runs hit a dct_perturb effect timeout under host load and were discarded, each rerun used a new empty output directory.
- Size gate: S=3782355 B, M=50000000 B, L=min(M,2S)=7564710 B; every render is strictly below L.

## Round 2 renders

| Case | Effects | Frame | Actual bytes | Actual/S | Actual/L | cap_hit | QC |
|---|---|---|---|---|---|---|---|
| video-album-cascade-all-no-edge | dct_perturb, pixel_perturb, ghost_composite, particles, frame_blend, frame_ghosting, gate_weave, camera_jitter, zoom_breathing, unsharp, curves, rotate, rotation_wobble, pip_composite | 1080x1920 | 6854265 | 1.812 | 0.906 | нет | passed |
| video-album-brightness-1-18 | brightness | 1080x1920 | 3633272 | 0.961 | 0.480 | нет | passed |

All renders passed integrity QC: black frames, freeze, flicker, crop, uniform frames, audio level.

## Album

Round 1: three real videos were sent to Telegram, one batch per candidate, message ids 1948, 1949, 1950. Round 2: two real videos were sent after the verdicts, one batch per candidate, message ids 1951, 1952.

Round 2 captions include the case id, cascade and parameters (rotate 4.0°, rotation_wobble 2.0°, self_blur scale 0.85 / zoom 1.3 / blur 50), review clip, 1080x1920, verdict format «ок / перебор / херня», the upper-bound rule and that no effect enters slots without approval.

## Verdicts

- `probe-video-brightness` (message 1948): «первая пересвет, я бы слабее делал на видео пересвет» → **перебор**. Named upper bound: «Ты говоришь, обычный диапазон до 1.18. Ну, окей, давай до 1.18 сделаем» → brightness ≤ 1.18, smaller values down to the engine minimum are allowed; the effect stays.
- `probe-video-cascade-all-with-approved` (message 1949) and `probe-video-cascade-approved-color` (message 1950): «просто чёрный фон, и как будто карандашом белым нарисована девушка... Это невозможно смотреть» → **херня**. Cause: edge_detect (white wires on black). edge_detect is rejected wholly; all candidates carrying it are removed: `probe-video-edge-detect`, `probe-video-cascade-particles-edge`, `probe-video-cascade-all-with-approved`, `probe-video-cascade-approved-color`.
- `video-album-cascade-all-no-edge` (message 1951) and `video-album-brightness-1-18` (message 1952): «Одобряю.» → **ок**. The cascade without edge_detect and its shown parameters are accepted; brightness stays ≤ 1.18. Solo brightness=1.18 is accepted with upper bound 1.18.

Status: `verdict_received`. Both round 2 candidates are approved; edge_detect stays rejected wholly and brightness above 1.18 stays rejected. No admission or held-out started.

- «ок» accepts the shown values and sets the upper bound to them.
- «перебор» lowers the bound: the shown value and anything stronger are excluded.
- «херня» rejects the candidate or effect wholly.
- Smaller values down to the engine minimum remain allowed.

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.5.0/video-album.json --output-dir $OUT_ALBUM --split tune --video-id voice/53_02_04 --no-contact-sheets
```
