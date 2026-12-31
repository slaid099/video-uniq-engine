# v0.6.0 evidence

- Version: `v0.6.0`; work order `admit-v060`; split `tune`.
- Corpus manifest `calibration/corpus/manifest.json`; review clip `voice/53_02_04`.
- Frame `1080x1920` (9:16); judge `2026-12-21.1`.
- Reports: `combo-tune`, `audio-chorus`, `audio-flanger`, `audio-compression`.

## Judge facts

| probe | comparisons | passed | failed | video broken | audio broken | both broken |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| audio effects | 72 | 0 | 72 | 0 | 0 | 0 |
| combo tune | 40 | 0 | 40 | 16 | 0 | 0 |

Judge pass is not an admission precondition: `both_fingerprints_broken=false`, `passed=0` and `failed>0` are recorded honestly and do not block.

## Verdicts and upper bounds

| lever | effect | status | upper bound | verdict |
| --- | --- | --- | --- | --- |
| A | `audio_time_warp` | rejected | none | `Текущий эффект отклоняю целиком. Давай следующее.` |
| B | `audio_modulation` | approved | weak | `Одобряю самый слабый.` |
| C | `audio_quiet_bed` | approved | 0.25 | `Одобряю самый сильный.` |
| new | `audio_chorus` | approved | strong | `Одобряю самый сильный` |
| new | `audio_flanger` | approved | strong | `Одобряю самый жёсткий` |
| new | `audio_compression` | approved | strong | `Одобряю самый сильный` |

Weaker and equal strong values are allowed; settings stronger than the approved album are excluded. The joint audio family pins B weak and lets C move in `[0.10, 0.25]`.

## Profiles and slots

Approved families: 25; profiles: 32; non-overlay: 30.
New audio options are appended to the `audio` slot; every option is an approved family and the slots stay one-choice-per-slot.

## Size and format

S 3782355 B, M 50000000 B, L 7564710 B; every shown strong album render is strictly below L with `cap_hit=false`; format 1080x1920 passed.

## Rerun

Commands use `$CORPUS_DIR`, `$OUT`, `$FFMPEG_DIR`, `$UV_CACHE_DIR` and `$CONTENT_ID_DIR` placeholders; no media or absolute paths live here.
