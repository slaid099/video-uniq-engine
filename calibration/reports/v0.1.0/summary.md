# Calibration summary v0.1.0

All numbers come from the real 12-video corpus: 5 voice and 7 music clips.
Candidate families stay unapproved until external review accepts the package.

## Modules

| module | runs | successes | failures | report |
| --- | ---: | ---: | ---: | --- |
| color | 24 | 24 | 0 | runs/v0.1.0/color-fix-r2/color/report.json |
| grain | 24 | 24 | 0 | runs/v0.1.0/final/grain/report.json |
| microgeometry | 24 | 24 | 0 | runs/v0.1.0/final/microgeometry/report.json |
| audio | 204 | 203 | 1 | runs/v0.1.0/final/audio/report.json |
| encoding | 24 | 24 | 0 | runs/v0.1.0/final/encoding/report.json |

VMAF statistics in module validation, combinations and profile results include only passing checks; skipped VMAF checks (`vmaf_not_applicable`) are excluded from every VMAF statistic and counted per module/category and per profile in `summary.json`.

## Encoding measurements

Measured from each rendered output with FFprobe stream bit rates and output file size; `planned` records the case CRF and AAC bitrate request.

### Voice and music aggregates

| category | runs | video kbps min/mean/max | audio kbps min/mean/max | size bytes min/mean/max |
| --- | ---: | --- | --- | --- |
| voice | 10 | 1231.813 / 2439.6159 / 4636.573 | 95.573 / 112.3839 / 131.593 | 863454.0 / 1654325.1 / 3083173.0 |
| music | 14 | 1468.363 / 3080.904214 / 5502.501 | 95.519 / 111.986071 / 128.493 | 1016346.0 / 2067874.857143 / 3642409.0 |

### Per-case values

| case | planned | category | runs | video kbps min/mean/max | audio kbps min/mean/max | size bytes min/mean/max |
| --- | --- | --- | ---: | --- | --- | --- |
| encoding-crf24-a128 | crf=24, audio=128 kbps | voice | 5 | 2323.477 / 3160.004 / 4636.573 | 127.697 / 128.9554 / 131.593 | 1591846.0 / 2130380.4 / 3083173.0 |
| encoding-crf24-a128 | crf=24, audio=128 kbps | music | 7 | 2524.617 / 3966.714286 / 5502.501 | 127.176 / 127.789429 / 128.493 | 1718643.0 / 2650222.285714 / 3642409.0 |
| encoding-crf28-a96 | crf=28, audio=96 kbps | voice | 5 | 1231.813 / 1719.2278 / 2561.479 | 95.573 / 95.8124 / 96.271 | 863454.0 / 1178269.8 / 1722195.0 |
| encoding-crf28-a96 | crf=28, audio=96 kbps | music | 7 | 1468.363 / 2195.094143 / 2923.977 | 95.519 / 96.182714 / 96.834 | 1016346.0 / 1485527.428571 / 1956472.0 |

## Families

| family | status | budget | evidence |
| --- | --- | ---: | --- |
| family/audio | candidate | 0.011619 | calibration/reports/v0.1.0/summary.json |
| family/color | candidate | 0.036226 | calibration/reports/v0.1.0/summary.json |
| family/color-grain | candidate | 0.054104 | calibration/reports/v0.1.0/summary.json |
| family/color-grain-audio | candidate | 0.054892 | calibration/reports/v0.1.0/summary.json |
| family/encoding | candidate | 0.038844 | calibration/reports/v0.1.0/summary.json |
| family/grain | candidate | 0.134251 | calibration/reports/v0.1.0/summary.json |
| family/microgeometry | candidate | 0.46452 | calibration/reports/v0.1.0/summary.json |
| family/microgeometry-encoding | candidate | 0.447273 | calibration/reports/v0.1.0/summary.json |

## Range validation

| family | cases | runs | successes | failures |
| --- | ---: | ---: | ---: | ---: |
| family/audio | 16 | 192 | 192 | 0 |
| family/color | 2 | 24 | 24 | 0 |
| family/color-grain | 2 | 24 | 24 | 0 |
| family/color-grain-audio | 2 | 24 | 24 | 0 |
| family/encoding | 2 | 24 | 24 | 0 |
| family/grain | 2 | 24 | 24 | 0 |
| family/microgeometry | 2 | 24 | 24 | 0 |
| family/microgeometry-encoding | 2 | 24 | 24 | 0 |

## Combinations

| family | case | status | runs | failures |
| --- | --- | --- | ---: | ---: |
| family/color-grain | combined-color-grain-safe | passed | 12 | 0 |
| family/color-grain | combined-color-grain-min | passed | 12 | 0 |
| family/microgeometry-encoding | combined-micro-encoding-safe | passed | 12 | 0 |
| family/microgeometry-encoding | combined-micro-encoding-min | passed | 12 | 0 |
| family/color-grain-audio | combined-color-grain-audio-safe | passed | 12 | 0 |
| family/color-grain-audio | combined-color-grain-audio-min | passed | 12 | 0 |

## Combination failures

| family | category | video | check | reason |
| --- | --- | --- | --- | --- |
| family/microgeometry-encoding | voice | voice/53_02_01 | face_preservation | matched_regions 1/3 below 0.6 at the original lower bound crop 4. |
| family/microgeometry-encoding | music | music/022 | face_preservation | matched_regions 1/2 below 0.6 at the first narrowed combined maximum. |
| family/color-grain | music | music/52_01_01 | face_preservation | matched_regions 1/2 below 0.6 at hue 60 with grain strength 18. |
| family/microgeometry-encoding | music | music/52_01_01 | face_preservation | matched_regions 1/2 below 0.6 at the full solo-family maxima. |

## Profiles

| profile | family | recipe | status | voice | music | repeat | vmaf skipped |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| calib/audio-1 | family/audio | 2747efe04ffb | passed | passed | passed | yes | 0 |
| calib/color-12 | family/color | af76c6b7d462 | passed | passed | passed | yes | 0 |
| calib/color-14 | family/color | 5f83daca577e | passed | passed | passed | yes | 0 |
| calib/color-grain-3 | family/color-grain | a14e659dd606 | passed | passed | passed | yes | 0 |
| calib/color-grain-audio-19 | family/color-grain-audio | a92145b71ea8 | passed | passed | passed | yes | 0 |
| calib/color-grain-audio-318 | family/color-grain-audio | e82ed9722974 | passed | passed | passed | yes | 0 |
| calib/encoding-55 | family/encoding | e8e6639ed7d4 | passed | passed | passed | yes | 0 |
| calib/grain-6 | family/grain | 111887d8eed0 | passed | passed | passed | yes | 0 |
| calib/microgeometry-2 | family/microgeometry | 77b7deea917c | passed | passed | passed | yes | 12 |
| calib/microgeometry-encoding-112 | family/microgeometry-encoding | 7955624c2e96 | passed | passed | passed | yes | 12 |

VMAF is not applicable (`vmaf_not_applicable`) to frame-mismatched microgeometry profiles `calib/microgeometry-2`, `calib/microgeometry-encoding-112`: 24 skipped VMAF checks are excluded from every VMAF statistic below. SSIM, PSNR and face guards still cover those runs.

## Color hue fix r2

| profile | hue range | rendered voice hue | rendered music hue | voice SSIM | music SSIM | voice face PSNR | music face PSNR | repeat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| calib/color-12 | 9.853..14.137 | 11.69..14.03 | 10.14..13.31 | 0.988062 / 0.990269 / 0.991832 | 0.98757 / 0.990615 / 0.993156 | 27.281996 / 32.226074 / 39.271349 | 27.369295 / 32.910644 / 38.698472 | yes |
| calib/color-14 | 6.518..11.402 | 9.13..9.94 | 7.05..11.25 | 0.988753 / 0.990686 / 0.992128 | 0.987665 / 0.990851 / 0.993086 | 25.649252 / 31.326167 / 40.632327 | 24.268305 / 34.581333 / 45.001791 | yes |

## Results

### voice

- Runs: 50, successes: 50, failures: 0
- SSIM min/mean/max: 0.54729 / 0.903565 / 0.992406
- PSNR min/mean/max: 12.793002 / 35.153338 / 47.024016
- VMAF min/mean/max (passing checks only, 40 of 50 runs, 10 skipped: vmaf_not_applicable=10): 91.296 / 97.875525 / 99.559
- Face crop PSNR min/mean/max: 18.859738 / 28.696379 / 41.178958
- Audio peak dBFS min/mean/max: -11.110737 / -4.680661 / -0.344105

### music

- Runs: 70, successes: 70, failures: 0
- SSIM min/mean/max: 0.56128 / 0.911076 / 0.993583
- PSNR min/mean/max: 11.235404 / 36.00345 / 47.458533
- VMAF min/mean/max (passing checks only, 56 of 70 runs, 14 skipped: vmaf_not_applicable=14): 92.028 / 98.896107 / 99.889
- Face crop PSNR min/mean/max: 21.159251 / 30.144819 / 45.001791
- Audio peak dBFS min/mean/max: -4.984887 / -2.604833 / -0.554327

## Corpus

| id | category | size | sha256 prefix |
| --- | --- | --- | --- |
| music/022 | music | 1080x1920 @ 24.0 fps | 51adc0224730 |
| music/023 | music | 1080x1920 @ 24.0 fps | 5a5ed4ef9288 |
| music/52_01_01 | music | 1080x1920 @ 24.0 fps | 3bf2b2edbd21 |
| music/52_01_02 | music | 1080x1920 @ 24.0 fps | 7f4968252c54 |
| music/52_01_03 | music | 1080x1920 @ 24.0 fps | 10a4c3223606 |
| music/52_77 | music | 1080x1920 @ 24.0 fps | 335807106eca |
| music/53_74 | music | 1080x1920 @ 24.0 fps | ccf778b4808f |
| voice/53_02_01 | voice | 1080x1920 @ 24.0 fps | e816d5621729 |
| voice/53_02_02 | voice | 1080x1920 @ 24.0 fps | 32c31fa7f762 |
| voice/53_02_03 | voice | 1080x1920 @ 24.0 fps | c6271212de02 |
| voice/53_02_04 | voice | 1080x1920 @ 24.0 fps | d2a991d8d366 |
| voice/53_02_05 | voice | 1080x1920 @ 24.0 fps | 218388a43239 |

## Rejected and boundary notes

### color
- selected `hue_shift`: Hue range endpoints 5 and 15 both passed the runtime guard on all 12 videos (color-hue-05 and color-hue-15), covering every declared endpoint; hue 15 measured SSIM 0.9872-0.9927, PSNR 38.98-44.01 dB, VMAF 98.10-99.88 and face crop PSNR 24.56-37.80, and hue 5 measured SSIM 0.9882-0.9934 and face crop PSNR 22.94-45.93. The previous 5..120 family range was retired after calib/color-12 and calib/color-14 rendered hue shifts of 64.6, 87.4, 65.7 and 27.2 degrees and were rejected by the user as visibly green despite passing every guard check; max 15.0 keeps the color shift in the natural range. New renders stayed at 10.14..14.03 degrees for calib/color-12 and 7.05..11.25 degrees for calib/color-14 across all 12 videos.
- rejected `hue_shift`: Visual-quality reject: the old family/color range 5.0..120.0 generated profile ranges 60.811442..110.079545 (calib/color-12) and 22.462044..78.625166 (calib/color-14); rendered hue_shift was 64.6, 87.4, 65.7 and 27.2 degrees and the user rejected color-12 and color-14 renders on voice/music as too green (Hulk) even though SSIM, PSNR, VMAF, face and audio guards all passed. The old 5.0..120.0 range is retired in favour of 5.0..15.0.
- rejected `hue_shift`: Old family/color range rejected as visual-quality failure: the 120-degree endpoint passed the runtime guard on 12/12 videos (SSIM 0.9310-0.9725, face crop PSNR 20.80-27.82) but produces visibly green/yellow color shift; retired after user review.
- rejected `hue_shift`: Full-corpus solo sweeps passed the guard at 150 and 180 on all 12 videos (SSIM 0.9167-0.9681 and 0.9091-0.9656; face crop PSNR 21.83-24.98 and 22.19-26.47), but both are rejected on visual quality as extreme color inversion; the current max is 15.0.
- rejected `brightness`: Brightness 1.12 failed face_preservation on voice 53_02_05 (crop PSNR 17.85 < 18); 1.10 only reached 18.49-18.50 and 1.06 left 2/3 face matches on voice 53_02_01, so the margin is too narrow.
- rejected `saturation`: Saturation 1.8-3.0 passed isolated probes but combined with hue 18 it failed face matching on voice 53_02_01 (matched regions 1/3); not selected for the color family.
- rejected `saturation+hue_shift`: Boundary rerun failed face_preservation on voice/53_02_01: matched_regions 1/3 below 0.6 (match_ratio 0.333).
- boundary `hue_shift` (safe_family_max): Full-corpus validation passed 12/12 videos (color-hue-15); SSIM 0.9872-0.9927, PSNR 38.98-44.01 dB, VMAF 98.10-99.88 and face crop PSNR 24.56-37.80 in color-fix-r2.
- boundary `hue_shift` (safe_family_min): Full-corpus validation passed 12/12 videos (color-hue-05); SSIM 0.9882-0.9934 and face crop PSNR 22.94-45.93 in color-fix-r2.
- boundary `hue_shift` (visual_quality_rejected_green): Rejected green example: old calib/color-12 on music/022 rendered hue_shift 87.4 degrees; the user rejected it on visual review as too green although every guard check passed. Contact sheet: approval/v0.1.0/contact_sheets/boundaries/color/music_rejected_green.png.
- boundary `hue_shift` (pass_but_rejected_quality): Old family max 120 passed the guard on 12/12 videos (SSIM 0.9310-0.9725, face crop PSNR 20.80-27.82) but produces visibly green/yellow shift and was rejected on visual quality; retired in favor of max 15.0.
- boundary `hue_shift` (pass_but_rejected_quality): Full-corpus solo sweep passed the guard on 12/12 videos (SSIM 0.9167-0.9681, face crop PSNR 21.83-24.98) but 150-degree rotation produces extreme color inversion and is rejected on visual quality.
- boundary `hue_shift` (pass_but_rejected_quality): Full-corpus solo sweep passed the guard on 12/12 videos (SSIM 0.9091-0.9656, face crop PSNR 22.19-26.47) but full complementary color inversion is rejected on visual quality.
- boundary `brightness` (failed_voice_probe): Exploratory probe1 failed face_preservation on voice.
- boundary `saturation+hue_shift` (failed_voice_boundary): Boundary rerun voice/53_02_01 failed matched_regions 1/3; music/53_74 passed with SSIM 0.9841.

### grain
- selected `noise_grain`: Probability 0.8 strength 8 and probability 1.0 strength 18 both passed all 12 videos (grain-p08-s8 and grain-p1-s18), covering every declared probability and strength endpoint; strength 18 at probability 1.0 measured SSIM 0.8657-0.9092 and face crop PSNR 23.05-40.38. Strength 12 at probability 0.8 passed probes with SSIM 0.961.
- rejected `noise_grain`: Passed probe1 but minimum SSIM 0.7172-0.7240 sits close to the 0.65 threshold; excluded to keep safe margin.
- rejected `noise_grain`: Failed ssim on both voice and music in probe2 and boundary rerun.
- boundary `noise_grain` (safe_family_max): Selected validation passed 12/12 videos.
- boundary `noise_grain` (pass_narrow_margin): Probe1 voice/music SSIM 0.7240/0.7172 against 0.65 threshold.
- boundary `noise_grain` (failed_both_categories): Probe2 and boundary rerun failed ssim on voice and music (0.3874 voice, 0.3694 music).

### microgeometry
- selected `crop_zoom`: Crop zoom endpoints 5 and 10 both passed the selected sweep on all 12 videos (crop-zoom-05 and crop-zoom-10); crop 10 measured SSIM 0.5355-0.6915 and face crop PSNR at least 19.68. Crop 4 failed face_preservation on voice/53_02_01 in the full-corpus range completion sweep (matched_regions 1/3 below 0.6), so the lower bound was narrowed to 5; crop 16 failed face_preservation on music/52_01_01 (matched_regions 1/2), so 10 keeps margin below that boundary.
- rejected `camera_jitter`: Failed vmaf on voice (0.016) and music (0.000), minimum 3.0 in probe1.
- rejected `rotation_wobble`: Failed psnr (15.78-16.94 < 17.7) and vmaf (0.0 < 30.4) on both categories in probe1.
- rejected `crop_zoom`: Failed face_preservation on voice/53_02_01 in the full-corpus range-completion sweep: source_faces 3, output_faces 2, matched_regions 1/3 below 0.6; crop 5-10 passed 12/12.
- rejected `crop_zoom`: Failed face_preservation on music/52_01_01 in the first full sweep: output_faces 1, matched_regions 1/2 below 0.6.
- rejected `crop_zoom`: Failed face_preservation on both voice and music in probe2 and boundary rerun.
- rejected `pixel_perturb`: Probes at strength 2/6/10 passed on two videos, but the effect was not selected for v0.1.0 families because full-corpus validation and render cost were not budgeted.
- boundary `crop_zoom` (safe_family_min): Selected validation passed 12/12 videos.
- boundary `crop_zoom` (failed_voice_lower_bound): Full-corpus range-completion sweep failed face_preservation on voice/53_02_01 (matched_regions 1/3 below 0.6).
- boundary `crop_zoom` (safe_family_max): Selected validation passed 12/12 videos.
- boundary `crop_zoom` (failed_music_boundary): First full sweep failed face_preservation on music/52_01_01.
- boundary `crop_zoom` (pass_narrow_margin): Probe2 passed both categories but voice face crop PSNR 19.23.
- boundary `crop_zoom` (failed_both_categories): Probe2 and boundary rerun failed face_preservation on voice and music.

### audio
- selected `audio_pitch`: Pitch 0.95 and 1.05 passed all 12 videos in the selected sweep.
- selected `audio_volume`: Volume 0.90 and 1.02 passed all 12 videos; 1.15 clipped voice.
- selected `audio_bass`: Bass -2.5 dB at probability 0.8 (audio-bass-p08-m25) and +2.5 dB at probability 1.0 (audio-bass-p1-25) passed all 12 videos; schema-extreme +/-20 dB probes passed guard on both voice and music but were rejected as extreme tonal reshaping.
- selected `audio_treble`: Treble -2.5 dB at probability 0.8 (audio-treble-p08-m25) and +2.5 dB at probability 1.0 (audio-treble-p1-25) passed all 12 videos; +20 dB failed audio_level clipping on both categories (peak 1.130962 dBFS voice, 0.165313 dBFS music above -0.1 dBFS).
- selected `audio_stereo_widen`: Stereo widen 0.8 at probability 0.8 (audio-stereo-widen-p08-08) and 1.4 at probability 1.0 (audio-stereo-widen-p1-14) passed all 12 videos; widen 10 passed guard through its limiter on both probe categories but was rejected as extreme widening.
- selected `loudnorm`: Single-pass loudnorm endpoints passed all 12 videos: I -16, TP -1.5, LRA 11 at probability 0.85 (audio-loudnorm-p085-min), I -16, TP -1, LRA 11 at probability 1.0 (audio-loudnorm-i16-tp1) and family max I -15, TP -1, LRA 9 (audio-family-max); extreme I -5, TP 0, LRA 20 failed audio_level clipping on voice (0.003164 dBFS) and music (0.033679 dBFS) above -0.1 dBFS.
- selected `audio_spectral_poison`: Guard passed all 12 videos at endpoints 17-19 kHz, level 0.001-0.003 and channel skip 0.2-0.4 (audio-spectral-poison-max 17 kHz/0.003/0.2, audio-spectral-poison-19k 19 kHz/0.003/0.2, audio-spectral-poison-skip04-low 17 kHz/0.001/0.4). All five voice clips run at 32 kHz (Nyquist 16 kHz), so 17-19 kHz cannot apply on voice: those runs are skipped by nyquist_exceeded or channel_skip and the effect applies only on music (19k case applied 6/12 runs, skip04-low 5/12). Audible 1 kHz level 0.1 probe passed guard but was rejected as audible.
- rejected `audio_volume`: Failed audio_level on voice 53_02_05 due to clipping (peak 0.712 dBFS above -0.1 dBFS) in probe1, selected sweep and boundary rerun.
- rejected `audio_volume`: Guard audio_level passed but output integrated loudness fell to -54.5/-52.1 LUFS with peaks near -42 dBFS; rejected as near-silence.
- rejected `audio_pitch`: Probe2 guard passed but 0.5 is extreme voice/music formant distortion and 1.07 is outside the selected 0.95-1.05 margin.
- rejected `audio_bass`: Schema-extreme +/-20 dB shelves passed guard on both voice/53_02_05 and music/53_74 (peaks -0.456/-4.064 dBFS), but are rejected as extreme tonal reshaping outside the selected -2.5..+2.5 dB margin.
- rejected `audio_treble`: Failed audio_level on both probe categories: peak 1.130962 dBFS (voice) and 0.165313 dBFS (music) exceed the -0.1 dBFS limit.
- rejected `audio_stereo_widen`: Passed guard on both probe categories because the effect ends with a limiter (peaks -2.630/-3.099 dBFS), but is rejected as extreme stereo widening outside the selected 0.8-1.4 margin.
- rejected `loudnorm`: Failed audio_level clipping on both probe categories: peak 0.003164 dBFS (voice) and 0.033679 dBFS (music) exceed -0.1 dBFS.
- rejected `audio_spectral_poison`: Passed guard on both probe categories (peaks -0.467/-2.833 dBFS) but 1 kHz pink noise at level 0.1 is audible; rejected as not inaudible poison.
- boundary `audio_volume` (failed_voice_probe): Probe1, selected sweep and hard boundary rerun failed audio_level on voice/53_02_05 clipping (peak 0.712 dBFS); music stayed below peak.
- boundary `audio_volume` (pass_but_rejected_quality): Near-silent output at -52.1..-54.5 LUFS, rejected by technical judgment.
- boundary `audio_pitch` (pass_but_rejected_quality): Guard passed on voice and music; extreme pitch shift not selected.
- boundary `audio_bass` (pass_but_rejected_quality): Schema-extreme +/-20 dB shelves passed guard on voice and music (peak -0.24..-4.06 dBFS); rejected as extreme tonal reshaping.
- boundary `audio_treble` (failed_both_categories): audio_level clipping on voice (peak 1.130962 dBFS) and music (0.165313 dBFS) above -0.1 dBFS.
- boundary `audio_stereo_widen` (pass_but_rejected_quality): Passed guard on both categories via its limiter (peaks -2.630/-3.099 dBFS); rejected as extreme stereo widening.
- boundary `loudnorm` (failed_both_categories): audio_level clipping on voice (peak 0.003164 dBFS) and music (0.033679 dBFS) above -0.1 dBFS.
- boundary `audio_spectral_poison` (pass_but_rejected_quality): Passed guard on both categories (peaks -0.467/-2.833 dBFS) but 1 kHz pink noise at level 0.1 is audible.
- boundary `audio_spectral_poison` (skipped_by_nyquist_on_voice): Voice clips are 32 kHz (Nyquist 16 kHz), so 17-19 kHz is skipped on every voice video (nyquist_exceeded unless channel_skip triggered first) and applies only on music.
- boundary `audio_family_max` (safe_family_max): Selected audio-family chain passed 12/12 videos.

### encoding
- selected `encoding`: CRF 28 with AAC 96 kbps and CRF 24 with AAC 128 kbps (both veryfast with faststart) passed the selected sweep on all 12 videos (encoding-crf28-a96 and encoding-crf24-a128), covering the declared CRF and bitrate endpoints; CRF 28 measured SSIM at least 0.9612 and VMAF at least 87.55. CRF 32 failed face_preservation on music/52_01_01 and CRF 38 failed on music/022, so 28 keeps margin. Measured output traffic averaged over 12 renders per case: CRF 24 / AAC 128 kbps averaged video 3631 kbps, audio 128.3 kbps, 2433622 bytes; CRF 28 / AAC 96 kbps averaged video 1997 kbps, audio 96.0 kbps, 1357503 bytes.
- rejected `encoding`: Failed face_preservation on music/52_01_01 in the narrowed sweep: output_faces 1, matched_regions 1/2 below 0.6.
- rejected `encoding`: Failed face_preservation on music/022 in the first full sweep: output_faces 1, matched_regions 1/2 below 0.6.
- rejected `encoding`: Passed probe2 on both categories but VMAF 39.2-39.9 and SSIM 0.859-0.874 sit close to the calibrated boundary; kept outside the candidate family.
- rejected `encoding`: Failed freeze on voice/53_02_05 in probe2 and hard boundary rerun; music passed at CRF 51.
- boundary `encoding` (safe_family_max): Selected validation passed 12/12 videos.
- boundary `encoding` (failed_music_boundary): Narrowed sweep failed face_preservation on music/52_01_01.
- boundary `encoding` (failed_music_boundary): First full sweep failed face_preservation on music/022.
- boundary `encoding` (pass_narrow_margin): Probe2 passed both categories; VMAF 39.2-39.9.
- boundary `encoding` (failed_voice_probe): Probe2 and hard boundary rerun failed freeze on voice; music completed.

## External artifacts

- Corpus root: `<corpus-root>`
- Raw runs: `runs/v0.1.0`
- Profile report: `runs/v0.1.0/color-fix-r2/profile-report.json`
- Combined report: `runs/v0.1.0/final/combined/report.json`
- Combined report: `runs/v0.1.0/final/combined-micro/report.json`
- Approval package: `approval/v0.1.0`
- Approval README: `approval/v0.1.0/README.md`

## Rerun commands

### verify-corpus

```bash
uv run python -m video_uniq_engine.calibration verify --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>"
```

### render-10-profiles

```bash
uv run python "<corpus-root>/runs/v0.1.0/tools/run_profiles.py" --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --profiles calib/audio-1 calib/color-12 calib/color-14 calib/color-grain-3 calib/color-grain-audio-19 calib/color-grain-audio-318 calib/encoding-55 calib/grain-6 calib/microgeometry-2 calib/microgeometry-encoding-112 --output-dir "<corpus-root>/runs/v0.1.0/rerun-profiles"
```

### live-calibration-test

```bash
PATH="<ffmpeg-static-bin>:$PATH" uv run pytest -m live tests/integration/calibration -q --no-cov
```

### sweep-color

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --cases "<corpus-root>/runs/v0.1.0/selected-inputs/color.json" --output-dir "<corpus-root>/runs/v0.1.0/rerun-color"
```

### sweep-grain

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --cases "<corpus-root>/runs/v0.1.0/selected-inputs/grain.json" --output-dir "<corpus-root>/runs/v0.1.0/rerun-grain"
```

### sweep-microgeometry

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --cases "<corpus-root>/runs/v0.1.0/selected-inputs/microgeometry.json" --output-dir "<corpus-root>/runs/v0.1.0/rerun-microgeometry"
```

### sweep-encoding

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --cases "<corpus-root>/runs/v0.1.0/selected-inputs/encoding.json" --output-dir "<corpus-root>/runs/v0.1.0/rerun-encoding"
```

### sweep-combined

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --cases "<corpus-root>/runs/v0.1.0/selected-inputs/combined.json" --output-dir "<corpus-root>/runs/v0.1.0/rerun-combined"
```

### sweep-audio

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --cases "<corpus-root>/runs/v0.1.0/selected-inputs/audio.json" --output-dir "<corpus-root>/runs/v0.1.0/rerun-audio"
```

### sweep-combined-micro

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --cases "<corpus-root>/runs/v0.1.0/selected-inputs/combined-micro.json" --output-dir "<corpus-root>/runs/v0.1.0/rerun-combined-micro"
```
