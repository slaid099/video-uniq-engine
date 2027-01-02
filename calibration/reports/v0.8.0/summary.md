# v0.8.0 admission summary

- version: `v0.8.0`; work order `admit-v080`; split `tune`; judge facts carry `2026-12-21.1`.
- approved families: 29; deterministic profiles: 40 (38 non-overlay, 2 overlay); effects: 68; slots: 9.
- metadata: every output strips all source tags, chapters, stream tags and the display matrix;
  rotation stays correct and fps stays the source value.
- resolution: `resolution-class-v1` maps each `profile_id` to exactly one class:
  `full_hd_1080x1920` (1080x1920, 9:16, 31 profiles) or `hd_720x1280` (720x1280, 9:16,
  9 profiles); Full HD is the majority, the source resolution never selects the class.
- fit: scale-to-cover plus centered crop, no pad or letterbox; QC expects the profile class frame.
- approval: `calibration/approvals/v0.8.0.json`; evidence: `calibration/reports/v0.8.0/evidence.json`.
- v0.7 probe/combo facts are preserved honestly: `both_fingerprints_broken=false`, `passed=0`,
  `failed>0`, QC clean; judge pass is not an admission precondition.
- album: not required and not sent; the class has no strength ladder and the user approved both
  classes and the Full HD skew verbatim on 2027-01-02.
- frame checks passed for both classes; strict size `output < min(50_000_000, 2 * source_size_bytes)`,
  `cap_hit=false` on the measured renders.
- range rule: `[engine_min, approved_max]`; values above the verdict are forbidden.
- the single v0.8.0 held-out belongs to `release-v080` and is recorded there once.

Rerun commands are listed in `summary.json` with `$CORPUS_DIR`, `$OUT`, `$ASSETS`, `$FFMPEG_DIR`,
`$UV_CACHE_DIR`, `$HEAVY_LOCK` and `$CONTENT_ID_DIR` placeholders.
