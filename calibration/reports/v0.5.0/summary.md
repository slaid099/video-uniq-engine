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
`brightness` 1.18 and pins the album values `rotate` 4.0,
`rotation_wobble` 2.0 and SELF-BLUR scale 0.85 / zoom 1.30 / blur 50 without
assets. B keeps depth <= 0.2, rate <= 4.0 Hz, echo_decay <= 0.1, reverb_room
<= 0.15, compression_ratio <= 2.5; C keeps level in [0.10, 0.25].

## Profiles

24 deterministic `calib/*` profiles cover every approved family, including two
overlay profiles and two combined profiles from different slots:
`calib/combo-cascade-audio-modulation` (video + B weak) and
`calib/combo-cascade-audio-quiet-bed` (video + C 0.25). Every approved id is
pinned to its family in the runtime blueprint; the hash fallback cannot
substitute an approved id. Effects, ranges and combined composition are
recorded per profile in `summary.json`; `non_overlay` excludes only the two
overlay profiles.

| Profile | Kind | Families | recipe_version |
| --- | --- | --- | --- |
| `calib/color-1` | family | `family/color` | `2dfeb7fa84df69f0b537440fa060dfaaed9981a54d0a99351277d1c1455338d0` |
| `calib/grain-8` | family | `family/grain` | `78b8a5583562aa98f3c49936c38247a18337c9b9dea947c23306292ade242623` |
| `calib/microgeometry-15` | family | `family/microgeometry` | `6fccce280cc6c106bda807a611155bae5b1dad97332b75bf78d6d56fa0d4ff32` |
| `calib/audio-3` | family | `family/audio` | `4d8d374bbe87952892a79b69fc4aefab1df3773823a24e2f885a0f9e0950b4e8` |
| `calib/encoding-10` | family | `family/encoding` | `43667a1a5537bb346149d74c382d86bc3d1be827e1590173a5f766a2a261177f` |
| `calib/color-grain-28` | family | `family/color-grain` | `258f507021321e60156a1ab212abba5f53e78d84df5d582209bcd6f124608f2f` |
| `calib/microgeometry-encoding-28` | family | `family/microgeometry-encoding` | `1f19c3f12e3fe55a16a4e016a787db4b5204338d7a4202e67922577e7a803ce3` |
| `calib/color-grain-audio-2` | family | `family/color-grain-audio` | `59b36d59633895a89f3bf0572cbafd7a9bb6d33f101379dce85c66117ed2be03` |
| `calib/color-grade-56` | family | `family/color-grade` | `77c6f97f7894409d2dc08bb0795b826e6449f8ef61afcfd48d5e56687d4ec7d4` |
| `calib/audio-rate-64` | family | `family/audio-rate` | `ead343124a99852518f104a6f9614a41fdb916fe4765b51d2445cd4a483b3b9b` |
| `calib/audio-midrange-echo-13` | family | `family/audio-midrange-echo` | `7298c74075755544f9a5bc3d372e82bc6ed96058f93a88b5d4ca259138661a7b` |
| `calib/overlay-max-61` | family | `family/overlay-max` | `1e96dc11f9062640ef55c42bacb0ab9a69ea595b5f774193bb2877ed44b034a8` |
| `calib/segment-speed-9` | family | `family/segment-speed` | `e1164ea1d86a1cf13ba8b9823f8bb8008845d46b442851b2cbb98a8a13626855` |
| `calib/speed-3` | family | `family/speed` | `3983fab8533db39f193bf8e6e3f69c4766f3c8d6cb1fd0d784db1128e2b2357f` |
| `calib/frame-repeat-6` | family | `family/frame-repeat` | `06d059347ee996e9507f4acc5ebb030699d2e1248089db253f2ee43efb1a31d2` |
| `calib/rotate-18` | family | `family/rotate` | `4f15157b6877330a2406859b70701d5c5848609b29396d49b1a0a6cb2ebafa05` |
| `calib/rotation-wobble-31` | family | `family/rotation-wobble` | `b733525b519b5da7f0869f2556065d45cf462fa71454297cd1cfba9d6d2b1ec9` |
| `calib/pip-composite-38` | family | `family/pip-composite` | `e42a813d96d20cbc00881d33119b91431a126ceafafe81e66150e87e1cbcc818` |
| `calib/cascade-all-no-edge-27` | family | `family/cascade-all-no-edge` | `4e5a4e5b89f10a0fbce3127dc4f5c0e51c5f0ed171a38f19098f35719f30f41e` |
| `calib/audio-modulation-34` | family | `family/audio-modulation` | `a109251b2d579006c625d2275dd1a838764cdef8455b7d8d5e79dec0d5fa6722` |
| `calib/audio-quiet-bed-51` | family | `family/audio-quiet-bed` | `54c330cc972456fbee78345ba889a9a2cba652cb7a358f826948e6bb1e97e93b` |
| `calib/overlay-max-82` | family | `family/overlay-max` | `45f42100c239b646c70f16b6e3d98c4b6b0ede3b85e08768111d0d11f21b95d0` |
| `calib/combo-cascade-audio-modulation` | combined | `family/cascade-all-no-edge` + `family/audio-modulation` | `867b5b273412657fce3b70b8e80c5fd9965edd863c67f71f4debd1ca9538d8d8` |
| `calib/combo-cascade-audio-quiet-bed` | combined | `family/cascade-all-no-edge` + `family/audio-quiet-bed` | `a664bb81836b9961d66fe91ffb5b1ffcf9735a6135094291ea603ee23520cfd2` |

`CHANNEL_SLOTS`, `assemble_channel_profile` and `PRODUCTION_PROFILES` keep
their contract.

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
