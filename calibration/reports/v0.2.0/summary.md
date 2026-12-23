# Calibration summary v0.2.0

Integrity-only QC on the tune split. Uniqueness is judged by the local
content-id build; visual quality is confirmed by the user.

## Approved slots

One approved option per slot; the empty option (nothing) is implicit.

- `color`: family/color, family/color-grade
- `grain`: family/grain
- `microgeometry`: family/microgeometry
- `overlay`: family/overlay-max
- `audio`: family/audio, family/audio-rate, family/audio-midrange-echo
- `segment_speed`: family/segment-speed
- `speed`: family/speed
- `frame_repeat`: family/frame-repeat
- `encoding`: family/encoding

## Approved families

| Family | Evidence | Budget |
| --- | --- | --- |
| `family/audio` | `calibration/reports/v0.1.0/summary.json` | 0.011619 |
| `family/audio-midrange-echo` | `calibration/reports/v0.2.0/evidence.json` | 0.0 |
| `family/audio-rate` | `calibration/reports/v0.2.0/evidence.json` | 0.0 |
| `family/color` | `calibration/reports/v0.1.0/summary.json` | 0.036226 |
| `family/color-grade` | `calibration/reports/v0.2.0/evidence.json` | 0.0 |
| `family/color-grain` | `calibration/reports/v0.1.0/summary.json` | 0.054104 |
| `family/color-grain-audio` | `calibration/reports/v0.1.0/summary.json` | 0.054892 |
| `family/encoding` | `calibration/reports/v0.1.0/summary.json` | 0.038844 |
| `family/frame-repeat` | `calibration/reports/v0.2.0/evidence.json` | 0.0 |
| `family/grain` | `calibration/reports/v0.1.0/summary.json` | 0.134251 |
| `family/microgeometry` | `calibration/reports/v0.1.0/summary.json` | 0.46452 |
| `family/microgeometry-encoding` | `calibration/reports/v0.1.0/summary.json` | 0.447273 |
| `family/overlay-max` | `calibration/reports/v0.2.0/evidence.json` | 0.0 |
| `family/segment-speed` | `calibration/reports/v0.2.0/evidence.json` | 0.0 |
| `family/speed` | `calibration/reports/v0.2.0/evidence.json` | 0.0 |

## Deterministic profiles

| Profile | Family | Recipe version |
| --- | --- | --- |
| `calib/audio-47` | `family/audio` | `1b6ecaedee6e088dce718e18c1698abb4f49a854595250efb156b36c0f9bccb0` |
| `calib/audio-midrange-echo-16` | `family/audio-midrange-echo` | `04fc4731e71aa349358986f99b7e634e8d3c5c3ee5517f6e1e40275dfbfa446d` |
| `calib/audio-rate-13` | `family/audio-rate` | `a735c0c6ee70939c9629901688b1b2bf931135336a8548529613d0e35c6f3852` |
| `calib/color-1` | `family/color` | `2dfeb7fa84df69f0b537440fa060dfaaed9981a54d0a99351277d1c1455338d0` |
| `calib/color-grade-61` | `family/color-grade` | `d09ad42cdffe2e8ea4f74ce4bcac12f8da0c35be348272c0a1b788901ba9c31a` |
| `calib/color-grain-54` | `family/color-grain` | `d074f70e77821c9a31670956caed863d4e3d655715fc5dd721ce67bf9eb19067` |
| `calib/color-grain-audio-13` | `family/color-grain-audio` | `33a14757dcd5c5b5c114977bd5c27e2d647360902a463a561cea5f7d35923c19` |
| `calib/encoding-9` | `family/encoding` | `0ec66e9e6054ad9a10d1ec74a7b8a068d9e04d176e6bdd8a0328a2d341d54995` |
| `calib/frame-repeat-1` | `family/frame-repeat` | `c361574e1e513f443b6652d8313487d0d8c37a583115fb33021a830c0a99a513` |
| `calib/grain-42` | `family/grain` | `3545e749c4cd9600acb52a483385bfae93f12d8c3e676f6152ebcb586b4a24ae` |
| `calib/microgeometry-3` | `family/microgeometry` | `471a86dd59f2149fa48bf7d7a9835ffb71784e5661f626c82b320250f813642b` |
| `calib/microgeometry-encoding-53` | `family/microgeometry-encoding` | `b5d9c74fe26759d75c24a9c7363cb11e5f2726d9bcb3b39b91c1206a6baf08e7` |
| `calib/overlay-max-16` | `family/overlay-max` | `3de20058fb17fb9e23958b0a756c17024453852b02e4ccda52db9edbe300a1c2` |
| `calib/overlay-max-39` | `family/overlay-max` | `571c6083afa3e98c2ce778e802391531ee96de1d3ef780122f6df59895f4f255` |
| `calib/segment-speed-13` | `family/segment-speed` | `9ab5a0d4ee759e3c7f3af7ca2700b9e2721c4df53b9cc578db3a0a856b0ca8dd` |
| `calib/speed-8` | `family/speed` | `9887bb22bc89bb68405fb5c0361956cc111867e70368d6ad540d655fe3cb82ec` |

## Baseline

- Judge version: `2026-12-21.1`
- Profiles: 10, comparisons: 80
- Failed: 80, unverified: 0
- Failure codes (integrity-only): `video_fingerprint_match`=80, `audio_fingerprint_match`=80

## Visual approval

- Date: 2026-12-23
- Seven solo ladders accepted at the strongest value; overlay accepted only at
  probability 1.0 (variant A).
- Control `control-max-slots` accepted.

## References

- Evidence: `calibration/reports/v0.2.0/evidence.json`
- Approval: `calibration/approvals/v0.2.0.json`

Rerun commands use `$CORPUS_DIR`, `$OUT`, `$FFMPEG_DIR`, `$UV_CACHE_DIR`,
`$ASSETS` and `$JUDGE_DIR` placeholders.
