# v0.6.0 admission summary

- Version: `v0.6.0`; evidence `calibration/reports/v0.6.0/evidence.json`;
  approval `calibration/approvals/v0.6.0.json`.
- Review clip `voice/53_02_04`; frame `1080x1920` (9:16).
- Corpus manifest `calibration/corpus/manifest.json`; judge `2026-12-21.1`.
- Pass of the judge does not block admission: the v0.6.0 audio probes and
  the combo tune are recorded with `passed=0` and both fingerprints kept.

## Slots

| Slot | Approved options |
| --- | --- |
| color | `family/color`, `family/color-grade` |
| grain | `family/grain` |
| microgeometry | `family/microgeometry`, `family/rotate`, `family/rotation-wobble`, `family/cascade-all-no-edge` |
| overlay | `family/overlay-max`, `family/pip-composite` |
| audio | `family/audio`, `family/audio-rate`, `family/audio-midrange-echo`, `family/audio-modulation`, `family/audio-quiet-bed`, `family/audio-chorus`, `family/audio-flanger`, `family/audio-compression`, `family/audio-modulation-quiet-bed` |
| segment_speed | `family/segment-speed` |
| speed | `family/speed` |
| frame_repeat | `family/frame-repeat` |
| encoding | `family/encoding` |

New approved families: `family/audio-chorus`, `family/audio-flanger`,
`family/audio-compression` and `family/audio-modulation-quiet-bed`. The
three clean effects keep their approved strong album values as the upper
bound; the joint audio family pins B weak and keeps C in `[0.10, 0.25]`.
All combined profiles are non-overlay and need no asset.

## Profiles

32 deterministic `calib/*` profiles cover every approved family: 8 new profiles join the 24 frozen v0.5.0 ids. Combined profiles join the cascade with one audio family from a
 different slot. Every id is pinned in the runtime blueprint.

| Profile | Kind | Families | recipe_version |
| --- | --- | --- | --- |
| `calib/audio-3` | family | `family/audio` | `4d8d374bbe87952892a79b69fc4aefab1df3773823a24e2f885a0f9e0950b4e8` |
| `calib/audio-chorus-71` | family | `family/audio-chorus` | `811aa3d58d6574f673c86d7633c95c6760a11bdff2aee22578736b8abb95015e` |
| `calib/audio-compression-73` | family | `family/audio-compression` | `521b27d29279eb67b8e5622f6b7008e72df882dae6e00b17236afc9127a5a629` |
| `calib/audio-flanger-72` | family | `family/audio-flanger` | `7f676b73e4dccd6a775f6b2b944a31aed86a3430153bd9ce64567f235024d370` |
| `calib/audio-midrange-echo-13` | family | `family/audio-midrange-echo` | `7298c74075755544f9a5bc3d372e82bc6ed96058f93a88b5d4ca259138661a7b` |
| `calib/audio-modulation-34` | family | `family/audio-modulation` | `a109251b2d579006c625d2275dd1a838764cdef8455b7d8d5e79dec0d5fa6722` |
| `calib/audio-modulation-quiet-bed-74` | family | `family/audio-modulation-quiet-bed` | `c5ae2b7d69f4375ff03d633dc97e1c15264be799f15cda3e3ccb4bb246d18eb9` |
| `calib/audio-quiet-bed-51` | family | `family/audio-quiet-bed` | `54c330cc972456fbee78345ba889a9a2cba652cb7a358f826948e6bb1e97e93b` |
| `calib/audio-rate-64` | family | `family/audio-rate` | `ead343124a99852518f104a6f9614a41fdb916fe4765b51d2445cd4a483b3b9b` |
| `calib/cascade-all-no-edge-27` | family | `family/cascade-all-no-edge` | `4e5a4e5b89f10a0fbce3127dc4f5c0e51c5f0ed171a38f19098f35719f30f41e` |
| `calib/color-1` | family | `family/color` | `2dfeb7fa84df69f0b537440fa060dfaaed9981a54d0a99351277d1c1455338d0` |
| `calib/color-grade-56` | family | `family/color-grade` | `77c6f97f7894409d2dc08bb0795b826e6449f8ef61afcfd48d5e56687d4ec7d4` |
| `calib/color-grain-28` | family | `family/color-grain` | `258f507021321e60156a1ab212abba5f53e78d84df5d582209bcd6f124608f2f` |
| `calib/color-grain-audio-2` | family | `family/color-grain-audio` | `59b36d59633895a89f3bf0572cbafd7a9bb6d33f101379dce85c66117ed2be03` |
| `calib/combo-cascade-audio-chorus` | combined | `family/cascade-all-no-edge`, `family/audio-chorus` | `b38d11db378d9507837b9e94608cd36a7ad1d3ebf54cf648be70c99626949328` |
| `calib/combo-cascade-audio-compression` | combined | `family/cascade-all-no-edge`, `family/audio-compression` | `215f120fa36d599544570a816604c1c2bbd2a1bdf25936f8d3c95ba1df76e2f9` |
| `calib/combo-cascade-audio-flanger` | combined | `family/cascade-all-no-edge`, `family/audio-flanger` | `df390293d718cfb766f33c8a27c3129d01c1f384ac66c845823b90b2d4d0c016` |
| `calib/combo-cascade-audio-modulation` | combined | `family/cascade-all-no-edge`, `family/audio-modulation` | `867b5b273412657fce3b70b8e80c5fd9965edd863c67f71f4debd1ca9538d8d8` |
| `calib/combo-cascade-audio-modulation-quiet-bed` | combined | `family/cascade-all-no-edge`, `family/audio-modulation-quiet-bed` | `8adb69c616be928a8096925cce058737037038f6d7dd0e5685c2615a54aabdfb` |
| `calib/combo-cascade-audio-quiet-bed` | combined | `family/cascade-all-no-edge`, `family/audio-quiet-bed` | `a664bb81836b9961d66fe91ffb5b1ffcf9735a6135094291ea603ee23520cfd2` |
| `calib/encoding-10` | family | `family/encoding` | `43667a1a5537bb346149d74c382d86bc3d1be827e1590173a5f766a2a261177f` |
| `calib/frame-repeat-6` | family | `family/frame-repeat` | `06d059347ee996e9507f4acc5ebb030699d2e1248089db253f2ee43efb1a31d2` |
| `calib/grain-8` | family | `family/grain` | `78b8a5583562aa98f3c49936c38247a18337c9b9dea947c23306292ade242623` |
| `calib/microgeometry-15` | family | `family/microgeometry` | `6fccce280cc6c106bda807a611155bae5b1dad97332b75bf78d6d56fa0d4ff32` |
| `calib/microgeometry-encoding-28` | family | `family/microgeometry-encoding` | `1f19c3f12e3fe55a16a4e016a787db4b5204338d7a4202e67922577e7a803ce3` |
| `calib/overlay-max-61` | family | `family/overlay-max` | `1e96dc11f9062640ef55c42bacb0ab9a69ea595b5f774193bb2877ed44b034a8` |
| `calib/overlay-max-82` | family | `family/overlay-max` | `45f42100c239b646c70f16b6e3d98c4b6b0ede3b85e08768111d0d11f21b95d0` |
| `calib/pip-composite-38` | family | `family/pip-composite` | `e42a813d96d20cbc00881d33119b91431a126ceafafe81e66150e87e1cbcc818` |
| `calib/rotate-18` | family | `family/rotate` | `4f15157b6877330a2406859b70701d5c5848609b29396d49b1a0a6cb2ebafa05` |
| `calib/rotation-wobble-31` | family | `family/rotation-wobble` | `b733525b519b5da7f0869f2556065d45cf462fa71454297cd1cfba9d6d2b1ec9` |
| `calib/segment-speed-9` | family | `family/segment-speed` | `e1164ea1d86a1cf13ba8b9823f8bb8008845d46b442851b2cbb98a8a13626855` |
| `calib/speed-3` | family | `family/speed` | `3983fab8533db39f193bf8e6e3f69c4766f3c8d6cb1fd0d784db1128e2b2357f` |

## Combo tune

5 cases, 40 comparisons, passed 0, failed 40, both broken 0. The joint B+C case never broke the audio fingerprint;
 it broke the video fingerprint on 4 of 8 tune videos, the same as the
 video+C control. Judge pass is not an admission condition.

## Size

S 3782355 B, M 50000000 B, L 7564710 B; the shown strong album renders
 are 3639276 B, 3642007 B and 3640662 B, all strictly below L with
 `cap_hit=false`. No new automatic size rejection in v0.6.0.

## Rerun

- `sweep` and `baseline` commands are recorded in `summary.json` and use
  `$CORPUS_DIR`, `$OUT`, `$FFMPEG_DIR`, `$UV_CACHE_DIR` placeholders.
