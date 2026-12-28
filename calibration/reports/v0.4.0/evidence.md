# v0.4.0 audio ladder evidence

- Version: `v0.4.0`
- Work order: `audio-ladder-v040`
- Corpus manifest: `calibration/corpus/manifest.json`
- Split: `tune`
- Review clip: `voice/53_02_04`
- Case file: `calibration/cases/v0.4.0/ladders.json`
- Candidate: `audio_replace`, family `ladder-audio-replace`, slot `audio` (first audio candidate from the tune probe)
- Status: `rejected`; the effect is rejected wholly by the user verdict

## Tune probe

| Case | Comparisons | Passed | Failed | Failure codes | Audio candidate |
| --- | ---: | ---: | ---: | --- | --- |
| `probe-audio-replace-weak` | 8 | 0 | 8 | `video_fingerprint_match` 8, `audio_fingerprint_match` 8 | false |
| `probe-audio-replace-medium` | 8 | 0 | 8 | `video_fingerprint_match` 8, `audio_fingerprint_match` 7 | true |
| `probe-audio-replace-strong` | 8 | 0 | 8 | `video_fingerprint_match` 8, `audio_fingerprint_match` 5 | true |

`video_fingerprint_match` may stay matched at the audio stage and is recorded as is.

## Ladder

| Value | Case | Strength | Probability | Channel skip | Seed | Runs | Successes | Failures | Baseline | Screen |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| weak | `ladder-audio-replace-weak` | 0.4 | 1.0 | 0.0 | 12642496149623385075 | 1 | 1 | 0 | failed: `video_fingerprint_match`, `audio_fingerprint_match` | passed |
| medium | `ladder-audio-replace-medium` | 0.7 | 1.0 | 0.0 | 5352209410709014949 | 1 | 1 | 0 | failed: `video_fingerprint_match` | passed |
| strong | `ladder-audio-replace-strong` | 1.0 | 1.0 | 0.0 | 14858166484218522215 | 1 | 1 | 0 | failed: `video_fingerprint_match`, `audio_fingerprint_match` | passed |

The sweep rendered 3 values on `voice/53_02_04`, 1 run per value, 3 successes, 0 failures. Each value was applied: no probability skip, no channel skip, no missing asset.

## Format and integrity

- Frame format: `1080x1920` (9:16), 24 fps, duration 5.167 s
- Video: unchanged; no video filters, geometry or timeline changes
- Audio stream: present, stereo 32000 Hz, channel layout preserved
- Audio level: passed (audible, not silence)
- Frames: passed (person recognizable, no noise or rectangles)
- Screen check: passed; all 3 values shown
- QC: all integrity checks passed for each render

## Size

- Source size S: `3782355` B
- Maximum output size M: `50000000` B (default)
- Limit formula: `L = min(M, 2 * S)`
- Limit L: `7564710` B
- Strict pass: `size < L` and `size < M`

| Value | Actual bytes | Ratio to source | Cap hit | Status |
| --- | ---: | ---: | --- | --- |
| weak | 3613560 | 0.955 | false | passed |
| medium | 3616296 | 0.956 | false | passed |
| strong | 3621437 | 0.957 | false | passed |

No file reached the limit and no file was deleted for size.

## Baseline

The tune baseline used an external one-entry manifest filtered to `voice/53_02_04`, not committed and deleted after the run.

- Judge version: `2026-12-21.1`
- Comparisons: 3; passed: 0; failed: 3
- Unverified: 0; judge errors: 0; render errors: 0
- Failure codes: `video_fingerprint_match` 3, `audio_fingerprint_match` 2

The repository manifest selects eight tune clips. The same baseline command against it reports `missing_renders` 21, `render_errors` 21 and `comparisons` 3 with `ok=false`; that run is invalid and is not acceptance.

## Album

- Files: 3
- Sent: true
- Message id: `1945`
- Status: `shown`
- Verdict format: ок / перебор / херня

### Captions

1. weak — ladder-audio-replace-weak. Лестница audio_replace (семейство ladder-audio-replace), слот audio, review_clip: voice/53_02_04. Значения: weak — ladder-audio-replace-weak, strength 0.4; medium — ladder-audio-replace-medium, strength 0.7; strong — ladder-audio-replace-strong, strength 1.0. Параметры: probability 1.0, channel_skip 0.0. Формат вердикта: ок / перебор / херня. Правило верхнего предела: «перебор» снижает верхний предел, «херня» отправляет эффект в брак целиком.
2. medium — ladder-audio-replace-medium. Лестница audio_replace (семейство ladder-audio-replace), слот audio, review_clip: voice/53_02_04. Значения: weak — ladder-audio-replace-weak, strength 0.4; medium — ladder-audio-replace-medium, strength 0.7; strong — ladder-audio-replace-strong, strength 1.0. Параметры: probability 1.0, channel_skip 0.0. Формат вердикта: ок / перебор / херня. Правило верхнего предела: «перебор» снижает верхний предел, «херня» отправляет эффект в брак целиком.
3. strong — ladder-audio-replace-strong. Лестница audio_replace (семейство ladder-audio-replace), слот audio, review_clip: voice/53_02_04. Значения: weak — ladder-audio-replace-weak, strength 0.4; medium — ladder-audio-replace-medium, strength 0.7; strong — ladder-audio-replace-strong, strength 1.0. Параметры: probability 1.0, channel_skip 0.0. Формат вердикта: ок / перебор / херня. Правило верхнего предела: «перебор» снижает верхний предел, «херня» отправляет эффект в брак целиком.

## Verdict

- Verdict: «херня»
- Quote: «ничего не слышно, даже на самой слабой версии, слишком сильный шум»
- Date: `2026-12-28`
- Album message id: `1945`
- Review clip: `voice/53_02_04`
- Interpretation: `rejected_wholly`
- Upper bound lowered: false
- Resend: false
- Admission started: false

`audio_replace` in the shown weak/medium/strong form is rejected wholly, including weak. The upper bound is not lowered: the effect goes to rejects as a whole. The album is not repeated and admission/held-out are not started.

## Rejected effects

- `audio_replace` (`ladder-audio-replace-weak`, `ladder-audio-replace-medium`, `ladder-audio-replace-strong`): slot `audio`, status `rejected`, upper bound not lowered.

## External artifacts and rerun commands

- Content-id judge version: `2026-12-21.1`
- Sweep output: external placeholder, media not committed
- Baseline output: external placeholder, media not committed
- One-entry manifest: external placeholder, not committed, deleted after the run
- Telegram media: external placeholder, album `1945`, not repeated

```bash
PATH=$FFMPEG_DIR:$PATH VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.4.0/ladders.json --output-dir $OUT/sweep --split tune --video-id voice/53_02_04 --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest $ONE_ENTRY_MANIFEST --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline --split tune --copies 1 --renders-dir $OUT/sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
uv run pytest tests/unit/calibration/test_v040_evidence.py -q --no-cov
```
