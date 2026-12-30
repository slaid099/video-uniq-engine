# v0.5.0 admission summary

- Version: `v0.5.0`; evidence `calibration/reports/v0.5.0/evidence.json`;
  approval `calibration/approvals/v0.5.0.json`.
- Review clip `voice/53_02_04`; frame `1080x1920` (9:16).
- Corpus manifest `calibration/corpus/manifest.json`; judge `2026-12-21.1`.

## Slots

| Slot | Approved options |
| --- | --- |
| color | `family/color`, `family/color-grade` |
| grain | `family/grain` |
| microgeometry | `family/microgeometry`, `family/rotate`, `family/rotation-wobble`, `family/cascade-all-no-edge` |
| overlay | `family/overlay-max`, `family/pip-composite` |
| audio | `family/audio`, `family/audio-rate`, `family/audio-midrange-echo`, `family/audio-modulation`, `family/audio-quiet-bed` |
| segment_speed | `family/segment-speed` |
| speed | `family/speed` |
| frame_repeat | `family/frame-repeat` |
| encoding | `family/encoding` |

New approved families: `family/cascade-all-no-edge`,
`family/audio-modulation`, `family/audio-quiet-bed`. The video cascade keeps
`brightness` <= 1.18, `rotate` <= 4.0, `rotation_wobble` <= 2.0 and SELF-BLUR
scale 0.85 / zoom 1.10-1.30 / blur 30-50 without assets. B keeps depth <= 0.2,
rate <= 4.0 Hz, echo_decay <= 0.1, reverb_room <= 0.15, compression_ratio
<= 2.5; C keeps level in [0.10, 0.25].

## Profiles

24 deterministic `calib/*` profiles cover every approved family, including two
overlay profiles and two combined profiles from different slots:
`calib/combo-cascade-audio-modulation` (video + B weak) and
`calib/combo-cascade-audio-quiet-bed` (video + C <= 0.25). `CHANNEL_SLOTS`,
`assemble_channel_profile` and `PRODUCTION_PROFILES` keep their contract.

## Verdicts

- Video: approved `cascade-all-no-edge` without `edge_detect`; `brightness`
  1.35 was перебор and lowered to 1.18; `edge_detect` rejected wholly.
- A `audio_time_warp`: rejected wholly, PR #124 closed, issue #116 closed.
- B `audio_modulation`: approved weak only, PR #127 merged.
- C `audio_quiet_bed`: approved strong 25%, upper bound 0.25, merged
  `1d50967`.
- Rejected: `audio_replace`, `audio_noise`/noise/wholesale replacement,
  format-changing `aspect_ratio_fill`/`pad`, `brightness_flicker` by size.

## Facts

- Video probe: 240 comparisons, 0 passed, 240 failed, video_broken 45.
- Audio probe: 40 comparisons, 0 passed, 40 failed, both_broken 0.
- Combo: 16 comparisons, 0 passed, 16 failed, both_broken 0,
  `both_fingerprints_broken=false`; recorded honestly. Judge pass does not
  block admission or release.
- Size: M 50,000,000 default, S 3,782,355, L 7,564,710, strict `output < L`;
  accepted sizes 6,854,265 / 3,633,272 / 6,612,498 / 5,412,394, no cap hit.
- QC is integrity-only; no visual-quality or face metrics.

Policy: the user verdict is the upper bound, ranges are
`[engine_min, approved_max]`, lower values are allowed and higher values are
forbidden. Approved effects accumulate version by version until content-id is
bypassed. Rerun commands with external placeholders are stored in
`evidence.json`.
