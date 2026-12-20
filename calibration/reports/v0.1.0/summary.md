# Calibration summary v0.1.0

All numbers come from the real 12-video corpus: 5 voice and 7 music clips.
Candidate families stay unapproved until external review accepts the package.

## Modules

| module | runs | successes | failures | report |
| --- | ---: | ---: | ---: | --- |
| color | 12 | 12 | 0 | runs/v0.1.0/final/color/report.json |
| grain | 12 | 12 | 0 | runs/v0.1.0/final/grain/report.json |
| microgeometry | 12 | 12 | 0 | runs/v0.1.0/final/microgeometry/report.json |
| audio | 132 | 131 | 1 | runs/v0.1.0/final/audio/report.json |
| encoding | 12 | 12 | 0 | runs/v0.1.0/final/encoding/report.json |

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

## Combinations

| family | case | status | runs | failures |
| --- | --- | --- | ---: | ---: |
| family/color-grain | combined-color-grain-safe | passed | 12 | 0 |
| family/microgeometry-encoding | combined-micro-encoding-safe | passed | 12 | 0 |
| family/color-grain-audio | combined-color-grain-audio-safe | passed | 12 | 0 |

## Combination failures

| family | category | video | check | reason |
| --- | --- | --- | --- | --- |
| family/microgeometry-encoding | music | music/022 | face_preservation | matched_regions 1/2 below 0.6 at the first narrowed combined maximum. |
| family/color-grain | music | music/52_01_01 | face_preservation | matched_regions 1/2 below 0.6 at the full solo-family maxima. |
| family/microgeometry-encoding | music | music/52_01_01 | face_preservation | matched_regions 1/2 below 0.6 at the full solo-family maxima. |

## Profiles

| profile | family | recipe | status | voice | music | repeat |
| --- | --- | --- | --- | --- | --- | --- |
| calib/audio-1 | family/audio | 2747efe04ffb | passed | passed | passed | yes |
| calib/color-12 | family/color | 311bbbc943be | passed | passed | passed | yes |
| calib/color-14 | family/color | fd36f0313689 | passed | passed | passed | yes |
| calib/color-grain-3 | family/color-grain | a14e659dd606 | passed | passed | passed | yes |
| calib/color-grain-audio-19 | family/color-grain-audio | a92145b71ea8 | passed | passed | passed | yes |
| calib/color-grain-audio-318 | family/color-grain-audio | e82ed9722974 | passed | passed | passed | yes |
| calib/encoding-55 | family/encoding | e8e6639ed7d4 | passed | passed | passed | yes |
| calib/grain-6 | family/grain | 111887d8eed0 | passed | passed | passed | yes |
| calib/microgeometry-2 | family/microgeometry | 8ac83807bfd6 | passed | passed | passed | yes |
| calib/microgeometry-encoding-21 | family/microgeometry-encoding | 596c84c67381 | passed | passed | passed | yes |

## Results

### voice

- Runs: 50, successes: 50, failures: 0
- SSIM min/mean/max: 0.543809 / 0.903675 / 0.992406
- PSNR min/mean/max: 12.878751 / 33.864264 / 47.024016
- VMAF min/mean/max: 0.0 / 78.301937 / 99.558841
- Face crop PSNR min/mean/max: 21.078458 / 27.961913 / 41.178958
- Audio peak dBFS min/mean/max: -10.988853 / -4.671776 / -0.344105

### music

- Runs: 70, successes: 70, failures: 0
- SSIM min/mean/max: 0.561282 / 0.911912 / 0.993583
- PSNR min/mean/max: 11.21165 / 34.904192 / 47.458533
- VMAF min/mean/max: 0.0 / 79.259951 / 99.889207
- Face crop PSNR min/mean/max: 22.017337 / 29.299064 / 40.26296
- Audio peak dBFS min/mean/max: -4.984887 / -2.612097 / -0.729703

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
- selected `hue_shift`: Hue 60 passed the guard on all 12 videos with SSIM 0.9638-0.9847 and face crop PSNR 23.10-29.45; hue 90 also passed both probe categories with SSIM 0.9556-0.9698 and face crop PSNR 23.28-26.22.
- rejected `brightness`: Brightness 1.12 failed face_preservation on voice 53_02_05 (crop PSNR 17.85 < 18); 1.10 only reached 18.49-18.50 and 1.06 left 2/3 face matches on voice 53_02_01, so the margin is too narrow.
- rejected `saturation`: Saturation 1.8-3.0 passed isolated probes but combined with hue 18 it failed face matching on voice 53_02_01 (matched regions 1/3); not selected for the color family.
- rejected `saturation+hue_shift`: Boundary rerun failed face_preservation on voice/53_02_01: matched_regions 1/3 below 0.6 (match_ratio 0.333).
- boundary `hue_shift` (safe_family_max): Selected validation passed 12/12 videos; see color sweep report.
- boundary `hue_shift` (safe_probe): Exploratory probe2 passed voice and music with SSIM 0.9556-0.9698.
- boundary `brightness` (failed_voice_probe): Exploratory probe1 failed face_preservation on voice.
- boundary `saturation+hue_shift` (failed_voice_boundary): Boundary rerun voice/53_02_01 failed matched_regions 1/3; music/53_74 passed with SSIM 0.9841.

### grain
- selected `noise_grain`: Probability 1.0 strength 18 passed all 12 videos with SSIM 0.8657-0.9092 and face crop PSNR 23.05-40.38; strength 12 at probability 0.8 passed probes with SSIM 0.961.
- rejected `noise_grain`: Passed probe1 but minimum SSIM 0.7172-0.7240 sits close to the 0.65 threshold; excluded to keep safe margin.
- rejected `noise_grain`: Failed ssim on both voice and music in probe2 and boundary rerun.
- boundary `noise_grain` (safe_family_max): Selected validation passed 12/12 videos.
- boundary `noise_grain` (pass_narrow_margin): Probe1 voice/music SSIM 0.7240/0.7172 against 0.65 threshold.
- boundary `noise_grain` (failed_both_categories): Probe2 and boundary rerun failed ssim on voice and music (0.3874 voice, 0.3694 music).

### microgeometry
- selected `crop_zoom`: Crop zoom 10 passed the selected sweep on all 12 videos with SSIM 0.5355-0.6915 and face crop PSNR at least 19.68; crop 16 failed face_preservation on music/52_01_01 (matched_regions 1/2), so 10 keeps margin below that boundary.
- rejected `camera_jitter`: Failed vmaf on voice (0.016) and music (0.000), minimum 3.0 in probe1.
- rejected `rotation_wobble`: Failed psnr (15.78-16.94 < 17.7) and vmaf (0.0 < 30.4) on both categories in probe1.
- rejected `crop_zoom`: Failed face_preservation on music/52_01_01 in the first full sweep: output_faces 1, matched_regions 1/2 below 0.6.
- rejected `crop_zoom`: Failed face_preservation on both voice and music in probe2 and boundary rerun.
- rejected `pixel_perturb`: Probes at strength 2/6/10 passed on two videos, but the effect was not selected for v0.1.0 families because full-corpus validation and render cost were not budgeted.
- boundary `crop_zoom` (safe_family_max): Selected validation passed 12/12 videos.
- boundary `crop_zoom` (failed_music_boundary): First full sweep failed face_preservation on music/52_01_01.
- boundary `crop_zoom` (pass_narrow_margin): Probe2 passed both categories but voice face crop PSNR 19.23.
- boundary `crop_zoom` (failed_both_categories): Probe2 and boundary rerun failed face_preservation on voice and music.

### audio
- selected `audio_pitch`: Pitch 0.95 and 1.05 passed all 12 videos in the selected sweep.
- selected `audio_volume`: Volume 0.90 and 1.02 passed all 12 videos; 1.15 clipped voice.
- selected `audio_bass`: Shelf +2.5 dB at probability 1.0 passed all 12 videos.
- selected `audio_treble`: Shelf +2.5 dB at 3 kHz and probability 1.0 passed all 12 videos.
- selected `audio_stereo_widen`: Widen 1.4 at probability 1.0 passed all 12 videos.
- selected `loudnorm`: Single-pass loudnorm I -16..-15, TP -1.5..-1.0, LRA 9..11 passed.
- selected `audio_spectral_poison`: High-frequency inaudible poison up to 19 kHz and level 0.003 passed.
- rejected `audio_volume`: Failed audio_level on voice 53_02_05 due to clipping (peak 0.712 dBFS above -0.1 dBFS) in probe1, selected sweep and boundary rerun.
- rejected `audio_volume`: Guard audio_level passed but output integrated loudness fell to -54.5/-52.1 LUFS with peaks near -42 dBFS; rejected as near-silence.
- rejected `audio_pitch`: Probe2 guard passed but 0.5 is extreme voice/music formant distortion and 1.07 is outside the selected 0.95-1.05 margin.
- boundary `audio_volume` (failed_voice_probe): Probe1, selected sweep and hard boundary rerun failed audio_level on voice/53_02_05 clipping (peak 0.712 dBFS); music stayed below peak.
- boundary `audio_volume` (pass_but_rejected_quality): Near-silent output at -52.1..-54.5 LUFS, rejected by technical judgment.
- boundary `audio_pitch` (pass_but_rejected_quality): Guard passed on voice and music; extreme pitch shift not selected.
- boundary `audio_family_max` (safe_family_max): Selected audio-family chain passed 12/12 videos.

### encoding
- selected `encoding`: CRF 28 with veryfast preset, AAC 96 kbps and faststart passed the selected sweep on all 12 videos with SSIM at least 0.9612 and VMAF at least 87.55; CRF 32 failed face_preservation on music/52_01_01 and CRF 38 failed on music/022, so 28 keeps margin.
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
- Profile report: `runs/v0.1.0/final-profiles/profile-report.json`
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
uv run python "<corpus-root>/runs/v0.1.0/tools/run_profiles.py" --manifest calibration/corpus/manifest.json --corpus-dir "<corpus-root>" --profiles calib/audio-1 calib/color-12 calib/color-14 calib/color-grain-3 calib/color-grain-audio-19 calib/color-grain-audio-318 calib/encoding-55 calib/grain-6 calib/microgeometry-2 calib/microgeometry-encoding-21 --output-dir "<corpus-root>/runs/v0.1.0/rerun-profiles"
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
