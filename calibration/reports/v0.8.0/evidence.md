# v0.8.0 admission evidence

- Version: `v0.8.0`; work order `admit-v080`; split `tune`.
- Approval: `calibration/approvals/v0.8.0.json`.
- Corpus manifest `calibration/corpus/manifest.json`; review clip `voice/53_02_04`.
- Classes: `full_hd_1080x1920` (1080x1920, 9:16) and `hd_720x1280` (720x1280, 9:16).
- Mapping `resolution-class-v1`, salt `video-uniq-engine/resolution-class/v1:`; Full HD is the majority.
- Approved families: 29; deterministic profiles: 40; non-overlay: 38; effects: 68; slots: 9.
- Historical artifacts stay frozen: `calibration/reports/v0.7.0/summary.json`,
  `calibration/reports/v0.7.0/evidence.json`, `calibration/approvals/v0.7.0.json`,
  `calibration/reports/v0.6.0/summary.json`, `calibration/approvals/v0.6.0.json`,
  `calibration/reports/v0.5.0/summary.json`, `calibration/approvals/v0.5.0.json`.

## Metadata

- Every output path uses `-map_metadata -1`, `-map_metadata:s -1`, `-map_chapters -1`,
  `rotate=0`, `-fflags +bitexact`, `-flags:v +bitexact` and the matching audio flag.
- Source `title`, `comment`, `encoder`, `creation_time`, `device`, `exif`, `location` and any
  other source tag are absent from the output; only structural container fields and the engine's
  own AVC compressor name remain and carry no source value.
- Chapters are empty; rotation side data is absent or zero; the frame keeps the correct display
  orientation after one autorotate.
- Applies to the main render, DCT extract, DCT pre-pass and the final file.
- fps is not touched: `fps_policy = source_unchanged`; devices are out of scope.
- Unit coverage: `tests/unit/render/test_encoding_cmd.py`,
  `tests/unit/effects/test_dct_commands.py`, `tests/unit/ffmpeg/test_ffmpeg.py`.
- Live coverage: `tests/integration/calibration/test_calibrated_profiles_live.py` and
  `tests/integration/sweep/test_qc_regressions.py` probe tags, chapters and rotation side data.

## Resolution classes

- `resolution-class-v1`: sha256(salt + profile_id); the first 8 digest bytes as a big-endian integer are reduced modulo 3; bucket 2 maps to hd_720x1280 and buckets 0/1 map to full_hd_1080x1920.
- Threshold: 3 buckets, HD bucket 2, Full HD buckets 0/1, Full HD share 2/3.
- Golden classes cover all 40 approved profiles and 5 channel representatives.
- 31 profiles are `full_hd_1080x1920`; 9 profiles are `hd_720x1280`.
- The class is a profile/channel attribute, never a family or effect attribute; `ProfileFamily`
  has no class field.
- The class and mapping version are part of the canonical profile and `recipe_version`; the seed
  therefore changes with the class, while the mapping stays stable across engine updates.
- Source resolution, source rotation and fps never choose the class.

## Geometry and QC

- Scale-to-cover plus centered crop, no pad, no letterbox, no aspect fill.
- Sources checked: 720x1280, 1080x1920, 240x320 rotated, 1920x1080 and an odd 321x241 source.
- `input_geometry` is the display size after the rotation swap; `source_geometry` is even;
  `expected_geometry` is always the profile class frame.
- QC is fail-closed over streams, frame size, output size, frame rate, duration, decode, hash,
  pixel format, color, black frames, freeze, flicker, crop, audio level and uniform frames.
- fps, VFR, duration, audio streams and source stream layout are preserved.

## Size and format

S 3782355 B, M 50000000 B, L 7564710 B; strict `output < L`.
Both measured class renders are below L with `cap_hit=false` and `status=passed`;
`output == L` or an unreadable size fails and deletes the output.

| profile | class | actual | ratio to source | cap hit | status |
| --- | --- | ---: | ---: | --- | --- |
| `calib/color-1` | `full_hd_1080x1920` | 3651730 | 0.965465 | false | passed |
| `calib/audio-3` | `hd_720x1280` | 1966316 | 0.519866 | false | passed |

Historical v0.7 size checks are preserved in `historical_size_checks`/v0.7 evidence.
`format_check` passed for both classes; `aspect_ratio_fill` and `pad` stay rejected.

## Judge facts

The v0.7 probe/combo facts are preserved: 72 audio comparisons and 48 combo comparisons,
`passed=0`, `failed>0`, `both_fingerprints_broken=false`, QC clean, judge `2026-12-21.1`.
Judge pass is not an admission precondition. The v0.8 held-out is recorded once in `release-v080`;
no judge result is invented here.

## Rerun

Commands use `$CORPUS_DIR`, `$OUT`, `$ASSETS`, `$FFMPEG_DIR`, `$UV_CACHE_DIR`, `$HEAVY_LOCK`
and `$CONTENT_ID_DIR` placeholders; no media or absolute paths live here.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR VIDEO_UNIQ_ENGINE_CORPUS_DIR=$CORPUS_DIR flock $HEAVY_LOCK nice -n 10 uv run pytest tests/integration/calibration/test_calibrated_profiles_live.py tests/integration/render/test_production_contract.py -q --no-cov
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run pytest tests/unit/calibration/test_v080_admission.py tests/unit/calibration/test_v080_profiles.py tests/unit/render/test_profiles.py -q --no-cov
```
