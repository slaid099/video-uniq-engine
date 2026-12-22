# v0.2.0 candidate sweep evidence (tune split)

This is a compact evidence record, not an approval record. Heldout split was not used. No media, contact sheets, baseline reports or raw judge output are committed.

## Baseline (v0.1.0 approval, real content-id judge)

| Fact | Value |
| --- | --- |
| judge_version | 2026-12-21.1 |
| ok | false |
| comparisons | 79 |
| passed | 0 |
| failed | 79 |
| unverified | 0 |
| judge_errors | 0 |
| render_errors | 1 |
| profiles | 10 |
| copies | 1 |
| failure_codes | audio_fingerprint_match=79, video_fingerprint_match=79 |

Baseline is a measured fact, not an admission gate. Similarity values and thresholds are not recorded. The single render error is a deterministic engine QC failure on the tune split, not an infrastructure error:

- video: voice/53_02_06, copy 0, attempt 0
- profile: calib/microgeometry-2
- seed: 1204901117873849762
- error: qc_failed, face_preservation
- metrics: crop_ssim_mean=0.66646, crop_ssim_min=0.241927 (threshold 0.7)
- repeat outcome: rendered again with the same seed, same qc_failed face_preservation; the pair was not excluded or masked
- comparison count: 79 completed + 1 render_errors = 80 planned (8 tune videos x 10 profiles x 1 copy)

## Candidate sweeps on tune

Candidates sweep: 64 planned runs (8 cases x 8 tune videos), 63 successes and 1 failure. Overlay sweep: 16 runs (2 cases x 8 tune videos), 16 successes and 0 failures.

| Case | Status | Runs | Successes | Failures | vmaf skipped | ssim worst | psnr worst | vmaf worst |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| candidate-audio-midrange-echo | accepted | 8 | 8 | 0 | 0 (none) | 0.988381 | 44.711507 | 97.903605 |
| candidate-audio-rate | accepted | 8 | 8 | 0 | 0 (none) | 0.988381 | 44.711507 | 97.903605 |
| candidate-color-grade | accepted | 8 | 8 | 0 | 0 (none) | 0.984533 | 34.907631 | 86.312606 |
| candidate-frame-repeat | rejected | 8 | 8 | 0 | 1 (time_map_required=1) | 0.971668 | 33.897732 | 97.903605 |
| candidate-overlay-max | accepted | 8 | 8 | 0 | 8 (vmaf_not_applicable=8) | 0.980245 | 30.637844 | n/a |
| candidate-overlay-min | accepted | 8 | 8 | 0 | 8 (vmaf_not_applicable=8) | 0.978320 | 30.221988 | n/a |
| candidate-segment-speed | rejected | 8 | 7 | 1 | 0 (none) | 0.866514 | 24.614155 | 58.739922 |
| candidate-segment-speed-audio-rate | rejected | 8 | 8 | 0 | 0 (none) | 0.864576 | 24.374892 | 54.661146 |
| candidate-speed | rejected | 8 | 8 | 0 | 4 (time_map_required=4) | 0.816162 | 22.138099 | 98.208063 |
| candidate-speed-frame-repeat | rejected | 8 | 8 | 0 | 4 (time_map_required=4) | 0.781562 | 19.358213 | 97.903605 |

Accepted families: family/color-grade, family/audio-rate, family/audio-midrange-echo, family/overlay-min, family/overlay-max.

## Rejected candidates

- candidate-segment-speed (segment_speed): Rejected: widened tune sweep with factors 0.90-1.10 failed 1 of 8 runs: music/022 failed engine QC (qc_failed: face_preservation; crop_ssim_mean 0.351807 < 0.70, crop_psnr_mean 17.415734 < 18.0, crop_ssim_min -0.285363). Successful runs also fall below metric floors: ssim worst 0.866514 < 0.90 (0.866514 on music/023, 0.877861 on music/011, 0.883069 on music/009); psnr worst 24.614155 < 30 (24.614155 on music/009, 24.772743 on music/011, 27.027900 on music/023, 27.070687 on voice/53_02_05, 29.831605 on voice/53_02_06); vmaf worst 58.739922 < 80 on music/009. Segment retiming with factors 0.90-1.10 cannot satisfy frame-aligned PSNR/VMAF/SSIM and face-preservation floors in the registered schema; the range is recorded for user visual review only.
- candidate-speed (speed): Rejected: engine QC skipped ssim, psnr, vmaf and face_preservation with reason time_map_required on tune runs voice/53_02_05, music/009, music/010 and music/022, so those checks are unverified; artifact metrics on the skipped music/009 run are ssim=0.816162 (<0.90) and psnr=22.138099 (<30). Speed changes shift frame timing and leave a hidden QC gap; the remaining 4 QC-passed runs pass metrics.
- candidate-segment-speed-audio-rate (audio_rate+segment_speed): Rejected: combination inherits segment_speed temporal retiming; metric floors violated on music runs (ssim worst 0.864576 < 0.90 and psnr worst 24.374892 < 30 on music/009; psnr 28.359872 on music/023, 29.354508 on music/022; vmaf worst 54.661146 < 80 on music/011).
- candidate-speed-frame-repeat (frame_repeat+speed): Rejected: combination with speed has engine QC skips (reason time_map_required) for ssim, psnr, vmaf and face_preservation on tune runs music/009, music/011, music/022 and music/023, leaving face preservation and metrics unverified; artifact metrics on the skipped music/011 run are ssim=0.781562 (<0.90) and psnr=19.358213 (<30). Speed/frame-repeat retiming cannot pass the frame-aligned QC/metric floors.
- candidate-frame-repeat (frame_repeat): Rejected: on tune run voice/53_02_06 where frame_repeat was applied, engine QC skipped ssim, psnr, vmaf and face_preservation with reason time_map_required, so face preservation and SSIM/PSNR/VMAF were not verified on that run. The other 7 tune runs passed artifact metrics but frame_repeat was probability-skipped, so no applied run has a verified face_preservation QC result. Cannot accept a family with a hidden QC gap; aligned time map or explicit QC verification is required.

No rejected case is listed in `families`. Overlay checks and QC failures are explicit.

## QC and metric review

The candidates sweep report has ok=false with failures=1, solely the rejected candidate-segment-speed QC failure; the overlay sweep report has ok=true, failures=0.

Accepted families are family/color-grade, family/audio-rate, family/audio-midrange-echo, family/overlay-min, family/overlay-max. Their runs have failures=0 and no skipped face_preservation, ssim, psnr or audio checks; overlay runs disclose vmaf_not_applicable (VMAF not applicable to overlay compositing) while SSIM >= 0.90, PSNR >= 30, face_preservation and audio silence/clip pass. Rejected candidate-frame-repeat is not accepted because its applied run voice/53_02_06 has QC skip reason time_map_required for ssim, psnr, vmaf and face_preservation, so face preservation was not verified on that run.

VMAF skip disclosure (from result JSON QC checks, excluded from VMAF metric statistics): voice vmaf_skipped=8 with vmaf_not_applicable=6 and time_map_required=2; music vmaf_skipped=17 with vmaf_not_applicable=10 and time_map_required=7; total 25 skipped runs. Skipped runs are excluded from VMAF stats (voice count=22, music count=32); vmaf_skipped and vmaf_skip_reasons are recorded per category and per case in evidence.json.

## Overlay decisions

- candidate-overlay-min: apply=5, skip=3; skip_reasons: probability_skip=3; asset_ids: cal-a; manifest_sha256: 2510557f4b81af6a812cdc18042759ac1464d4e972f76a3cd2112dc28677e3f7
- candidate-overlay-max: apply=8; skip_reasons: none; asset_ids: cal-a; manifest_sha256: 2510557f4b81af6a812cdc18042759ac1464d4e972f76a3cd2112dc28677e3f7

For candidate-overlay-max every tune render has overlay.decision == "apply" with asset_id=cal-a and manifest_sha256=2510557f4b81af6a812cdc18042759ac1464d4e972f76a3cd2112dc28677e3f7. For candidate-overlay-min both apply and probability_skip are expected and accepted.

Skipped QC checks by case (from result JSON): candidate-frame-repeat has 1 run (voice/53_02_06) skipping ssim, psnr, vmaf and face_preservation with time_map_required; candidate-speed has 4 runs (voice/53_02_05, music/009, music/010, music/022) skipping the same checks with time_map_required; candidate-speed-frame-repeat has 4 runs (music/009, music/011, music/022, music/023) skipping the same checks with time_map_required; candidate-overlay-min and candidate-overlay-max have 8 runs each skipping only vmaf with vmaf_not_applicable. Accepted families contain no face_preservation, ssim or psnr skips. The widened candidate-segment-speed sweep skipped no QC checks; its tune run voice/53_02_04 recorded a non-blocking uniform_frames warn with reason time_map_required (1 sampled frame had no reliable source match), with ssim=0.934706, psnr=30.438127 and vmaf=86.893862 still computed and passing. No VMAF skip was added or removed by the widened case, so the voice/music VMAF skip counts and statistics above are unchanged.

## Range validation and budget

Every declared `*_min` / `*_max` parameter of every accepted family is listed in `range_validation` with the tested case and run counts:

- family/color-grade: contrast_max=1.06, contrast_min=0.94, gamma_max=1.06, gamma_min=0.94 (runs=8, successes=8, failures=0)
- family/audio-rate: audio_rate_max=1.03, audio_rate_min=0.97 (runs=8, successes=8, failures=0)
- family/audio-midrange-echo: audio_echo_decay_max=0.05, audio_echo_decay_min=0.02, audio_echo_delay_max=80, audio_echo_delay_min=40, audio_echo_probability_max=0.3, audio_echo_probability_min=0.15, audio_midrange_max=2.0, audio_midrange_min=-2.0, audio_midrange_probability_max=0.4, audio_midrange_probability_min=0.2 (runs=8, successes=8, failures=0)
- family/overlay-min: overlay_opacity_max=0.35, overlay_opacity_min=0.15, overlay_probability_max=0.5, overlay_probability_min=0.5, overlay_scale_max=1.2, overlay_scale_min=0.8 (runs=8, successes=8, failures=0)
- family/overlay-max: overlay_opacity_max=0.35, overlay_opacity_min=0.15, overlay_probability_max=1.0, overlay_probability_min=1.0, overlay_scale_max=1.2, overlay_scale_min=0.8 (runs=8, successes=8, failures=0)
- candidate-segment-speed (rejected candidate, not an accepted family): factor_max=1.10, factor_min=0.90 (runs=8, successes=7, failures=1)

Budget formula: `budget = max(0.0, 1.0 - mean_ssim)` computed from tune sweep runs of the case. In v0.1.0 this field was metadata; it is not presented as a verified gate in v0.2.0.

## External artifacts and rerun commands

Baseline outputs, sweep outputs, result JSON files and contact sheets are external only (not committed). `baseline_outputs_committed` is false. Placeholders: `$CORPUS_DIR` is the corpus directory, `$OUT` is the external output directory, `$ASSETS` is the overlay assets directory, `$FFMPEG_DIR` holds ffmpeg/ffprobe, `$JUDGE_DIR` is the content-id checkout, and the repeat-command input is the corpus video at videos/voice/53_02_06 with its native video extension.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline-v0.1.0-tune --approvals calibration/approvals/v0.1.0.json --split tune --copies 1 --judge-cmd "uv run --directory $JUDGE_DIR --no-sync content-id" --timeout 120
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.2.0/candidates.json --output-dir $OUT/sweep-candidates --split tune
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.2.0/overlay.json --output-dir $OUT/sweep-overlay --split tune --overlay-manifest $ASSETS/overlay-manifest.json
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR video-uniq-engine render --seed 1204901117873849762 --input $CORPUS_DIR/videos/voice/53_02_06 --output $OUT/retest-baseline-microgeometry-2 --profile calib/microgeometry-2 --copy-index 0 --attempt 0 --result $OUT/retest-baseline-microgeometry-2.json
```

Determinism check: the failed baseline render was repeated with seed 1204901117873849762 and reproduced qc_failed face_preservation (crop_ssim_mean=0.66646, crop_ssim_min=0.241927). No contact sheets or media are referenced by path in this file.
