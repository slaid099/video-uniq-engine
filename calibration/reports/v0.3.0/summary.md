# Calibration summary v0.3.0

Integrity-only QC. Uniqueness is judged by the local content-id build as a black
box: only pass/fail, failure codes and `judge_version` are recorded. Visual
quality is confirmed by the user, and the user's verdict outweighs any metric.

## Frame format 9:16

- Output frame: `1080x1920`, aspect `9:16` (Shorts).
- Effects that change the aspect ratio or frame size are forbidden by default.
  They are allowed only after an explicit user request recorded verbatim.
- `aspect_ratio_fill` was rejected by the user on `2026-12-27`: the ladder
  produced `1080x1600` / `1080x1300` / `1080x1080` (weak/medium/strong).
- `pad` was rejected on frame format: the ladder produced `1086x1926` /
  `1120x1960` / `1180x2020` (weak/medium/strong) and was not shown.
- `rotate`, `rotation_wobble` and SELF-BLUR `pip_composite` keep `1080x1920`.

## Verdict rule: upper bound

The user's verdict is the upper bound of the allowed range:

- accepted range: `[engine_min, approved_max]`, both bounds inclusive;
- every value below `approved_max` inside the effect schema is allowed;
- values above `approved_max` are forbidden;
- «перебор» lowers the upper bound (the value and stronger ones are excluded);
- «херня» rejects the effect entirely;
- explicit exceptions exist only when the user names them separately;
- the rule applies to all current and future effects, including judge update
  cycles.

## Approved slots

One approved option per slot; the empty option (nothing) is implicit.

- `color`: family/color, family/color-grade
- `grain`: family/grain
- `microgeometry`: family/microgeometry, family/rotate, family/rotation-wobble
- `overlay`: family/overlay-max, family/pip-composite
- `audio`: family/audio, family/audio-rate, family/audio-midrange-echo
- `segment_speed`: family/segment-speed
- `speed`: family/speed
- `frame_repeat`: family/frame-repeat
- `encoding`: family/encoding

`control-max-slots` is rejected by the user and is not a family, slot option or
upper bound for combinations. Combinations are assembled only from effects
approved one by one, across different slots.

## Approved families

| Family | Evidence | Key range |
| --- | --- | --- |
| `family/rotate` | `calibration/reports/v0.3.0/evidence.json` | `rotate_min=-180.0`, `rotate_max=4.0` |
| `family/rotation-wobble` | `calibration/reports/v0.3.0/evidence.json` | `rotation_wobble_depth_min=0.0`, `rotation_wobble_depth_max=2.0` |
| `family/pip-composite` | `calibration/reports/v0.3.0/evidence.json` | `self_blur`, scale `[0.85, 0.85]`, zoom `[1.10, 1.30]`, blur `[30.0, 50.0]`, no asset |

The fifteen v0.1.0/v0.2.0 families keep their ids, evidence and ranges. The
complete list is in `summary.json` and `FAMILIES`.

## Deterministic profiles

`summary.json` lists 19 deterministic `calib/*` profiles covering every approved
family, including two `family/overlay-max` profiles with
`overlay_probability_min > 0` and one `family/pip-composite` SELF-BLUR profile.
Profiles sample values inside their family ranges and never exceed the approved
upper bound (`rotate <= 4.0`, `rotation_wobble_depth <= 2.0`, SELF-BLUR scale
`0.85`). Profiles with `family/pip-composite` do not use the `overlay` effect
and do not need assets or an overlay manifest.

## Probe and ladders

- Judge version: `2026-12-21.1`; split: `tune`; review clip: `voice/53_02_04`.
- Probe: 296 comparisons, 0 passed, 296 failed; failure codes
  `video_fingerprint_match` and `audio_fingerprint_match`.
- Eight solo ladders with exactly three values weak/medium/strong; 24 rendered
  values, 18 shown, 6 rejected before the album.
- `rejected_effects`: `audio_replace` and `curves` (probability skip on weak and
  medium values); `brightness_flicker` (rejected by size); `aspect_ratio_fill`
  and `pad` (frame format); previous asset-based `pip_composite` album `1938`
  is INVALID.

### `rotate`

- Values: weak `2.0`, medium `6.0`, strong `12.0`.
- User verdict (verbatim): «2° — нормально; 6° — уже многовато; предел визуально
  3–4°».
- Accepted range `[-180.0, 4.0]`, upper bound `4.0`; medium and strong are
  «перебор» and are not admitted.
- Album message id `1932`; frame `1080x1920`; sizes `3634734` / `3584023` /
  `3398474` B, ratios `0.96` / `0.95` / `0.90`, cap hit false, size passed.

### `rotation_wobble`

- Values: weak depth `2.0`, medium `5.0`, strong `10.0`.
- User verdict (verbatim): «2 градуса, т.е. самый слабый вариант берем».
- Accepted range `[0.0, 2.0]`, upper bound `2.0`; medium and strong are
  «перебор» and are not admitted.
- Album message id `1935`; frame `1080x1920`; sizes `4310463` / `4446801` /
  `4407331` B, ratios `1.14` / `1.18` / `1.17`, cap hit false, size passed.

## SELF-BLUR

- `pip_composite` mode `self_blur`, slot `overlay`, no external asset, no
  `overlay` effect, `pip_require_asset=false`.
- Three weak clips with distinct seeds, `1080x1920`, tune judge
  `2026-12-21.1`: 3 comparisons, 0 passed, 3 failed (video and audio
  fingerprint matches). Tune pass/fail is recorded as observed.
- Album message id `1942`; sizes `3154525` / `3139583` / `3142037` B, ratios
  `0.834` / `0.830` / `0.831`, all `< L = 7564710` B; frame and size checks
  passed.
- User verdict (verbatim): «Нормально, все нормальные варианты. Практически не
  отличается. По мне — всё заебись».
- Accepted: scale `[0.85, 0.85]` as the strength upper bound (never below
  `0.85`), zoom `[1.10, 1.30]`, blur sigma `[30.0, 50.0]`.
- Previous asset-based album `1938` (`pip` / `split_screen`, scale `0.85` /
  `0.55` / `0.1`) is INVALID and is not repeated or admitted.

## Size policy and facts

- `max_output_bytes` default `50000000` B, source `default`; the engine has no
  upper cap and does not hardcode a 200 MB limit.
- Internal ratio `K=2` is not exposed. Limit formula:
  `L = min(max_output_bytes, 2 * source_size_bytes)`.
- Review clip S `3782355` B, L `7564710` B. Strict pass is `size < L`;
  `size == L` or an unreadable size fails closed.
- `brightness_flicker` (slot `color`, album `1929`): sizes `66159995` /
  `119424553` / `127955375` B, ratios `17.5` / `31.6` / `33.8`; status
  `rejected_by_size`, files deleted, not shown, album not repeated. No verdict
  is invented.
- `rotate` and `rotation_wobble` passed size with cap hit false (numbers above).
- SELF-BLUR passed size with cap hit false (numbers above).
- Cap hit `size * 100 >= 95 * L` on an accepted effect requires rechecking the
  tune pass/fail before admission; it is not a pass by itself.

## Confirmation and artifacts

- Evidence: `calibration/reports/v0.3.0/evidence.json`.
- Approval: `calibration/approvals/v0.3.0.json` (hashes of this summary and
  `summary.json`, `visual_approval` with verbatim verdicts).
- Rejected `control-max-slots`: «каша: шум и прямоугольники, человека нет;
  больше не рендерить и не показывать». It was not rendered or shown in this
  round and is not a basis for combinations.
- Media, renders and external reports are not committed.
