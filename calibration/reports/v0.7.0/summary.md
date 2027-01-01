# v0.7.0 admission summary

- version: `v0.7.0`; split: `tune`; judge: `2026-12-21.1`.
- approved families: 29; deterministic profiles: 40.
- new approved effects: `audio_eq_tilt` strong, `audio_stereo_expand` strong, `audio_room_reverb` strong.
- approved joint audio: chorus strong + flanger strong + compression strong + B weak + C level `[0.10, 0.25]`.
- combo-tune: honest `both_fingerprints_broken=false`, `passed=0`, `failed=48`, `qc_passed=48`.
- pass судьи не блокирует допуск и релиз; `passed=0` не является ошибкой.
- frame: 1080x1920 9:16; strict size `output < min(50_000_000, 2 * source_size_bytes)`; no cap hits.
- range rule: `[engine_min, approved_max]`; values above the verdict are forbidden.

Rerun commands are listed in `summary.json` with `$CORPUS_DIR`, `$OUT` and related placeholders.
