# v0.5.0 evidence

- Version: `v0.5.0`, work order `admit-v050`.
- Split: `tune`; corpus manifest `calibration/corpus/manifest.json`.
- Judge version: `2026-12-21.1` (external black box).
- Review clip: `voice/53_02_04`; frame `1080x1920` (9:16).
- Reports: `probe-video.json`, `video-album.json`, `probe-audio.json`,
  `audio-quiet-bed.json`, `audio-modulation.json`, `combo.json` under
  `calibration/reports/v0.5.0/`.

## Video lever

Approved cascade `cascade-all-no-edge` from `video-album.json` without
`edge_detect`: `dct_perturb`, `pixel_perturb`, `ghost_composite`, `particles`,
`frame_blend`, `frame_ghosting`, `gate_weave`, `camera_jitter`,
`zoom_breathing`, `unsharp`, `curves`, `rotate`, `rotation_wobble`,
`pip_composite`, `brightness`.

Upper bounds: `brightness` 1.18, `rotate` 4.0, `rotation_wobble` 2.0,
SELF-BLUR scale 0.85 / zoom 1.10-1.30 / blur 30-50, no assets. Every approved
cascade profile and both combined profiles use the album pins: `brightness`
1.18, `rotate` 4.0, `rotation_wobble` 2.0, SELF-BLUR scale 0.85 / zoom 1.30 /
blur 50. `edge_detect` was shown and rejected wholly; it is absent from every
family and slot.

## Audio levers

- A `audio_time_warp`: rejected wholly, verdict "Текущий эффект отклоняю
  целиком. Давай следующее."; PR #124 closed, issue #116 closed; values
  1.0/0.25/0.50/0.80 excluded.
- B `audio_modulation`: approved weak only, verdict "Одобряю самый слабый.";
  depth 0.2, rate 4.0 Hz, echo_decay 0.1, reverb_room 0.15,
  compression_ratio 2.5; PR #127 merged. Medium and strong are excluded.
- C `audio_quiet_bed`: approved strong 25%, verdict "Одобряю самый сильный.";
  level range [0.10, 0.25], upper bound 0.25; merged `1d50967`. Shown values
  were weak 0.10, medium 0.175, strong 0.25.
- `audio_replace` stays rejected wholly; `audio_noise`, whisper and wholesale
  replacement were not approved.
- The closed `audio-album.json` from issue #116 is not required; A is recorded
  as rejected by fact.

## Profiles

24 approved profiles over 21 approved families: 22 non-overlay profiles,
including `calib/cascade-all-no-edge-27` and the combined
`calib/combo-cascade-audio-modulation` (B weak) and
`calib/combo-cascade-audio-quiet-bed` (C 0.25), plus two overlay profiles.
Every id is pinned to its family composition and `recipe_version` in
`evidence.json`; the rows match `summary.json` and the runtime blueprint.

## Probe and combo facts

- Video probe: 240 comparisons, 0 passed, 240 failed, video_broken 45,
  audio_broken 0, both_broken 0.
- Audio probe: 40 comparisons, 0 passed, 40 failed, video_broken 0,
  audio_broken 0, both_broken 0.
- Combo: 16 comparisons, 0 passed, 16 failed, both_broken 0,
  `both_fingerprints_broken=false`, judge errors 0, unverified 0, QC 16/16,
  format 16/16. The judge result is recorded honestly and does not block
  admission or release.

## Format and size

- Every accepted candidate keeps `1080x1920` (9:16); format-changing effects
  are rejected by default (`aspect_ratio_fill`, `pad`).
- Size policy: `M` 50,000,000 (default), `S` 3,782,355, `L` 7,564,710,
  strict `output < L`. Accepted sizes: cascade 6,854,265; brightness
  3,633,272; B weak 6,612,498; C strong 5,412,394. No cap hit.
- `brightness_flicker` was auto-rejected by size with deleted files and
  `shown=false`; `brightness` 1.35 was shown and lowered to the 1.18 bound.

## External inputs

`$CORPUS_DIR`, `$ASSETS`, `$OUT`, `$FFMPEG_DIR`, `$UV_CACHE_DIR`,
`$HEAVY_LOCK`, `$CONTENT_ID_DIR`. Rerun commands are stored in
`evidence.json`.

Policy: the user verdict is the upper bound; ranges are
`[engine_min, approved_max]`; lower values inside the engine schema are
allowed and higher values are forbidden. Judge pass is not required for
admission.
