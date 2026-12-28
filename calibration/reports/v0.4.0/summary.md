# v0.4.0: `audio_replace` rejected

- Статус: `rejected`, admission не выполнялся.
- Дата: 2026-12-28.
- Split: `tune`; review clip: `voice/53_02_04`.
- Судья: `2026-12-21.1`, чёрный ящик: только pass/fail, failure codes,
  `judge_version` и totals.
- Evidence: `calibration/reports/v0.4.0/evidence.json`.

## Вердикт

- Вердикт: «херня».
- Дословно: «ничего не слышно, даже на самой слабой версии, слишком сильный
  шум».
- Telegram-альбом: 1945; значений 3: weak / medium / strong.
- Параметры: strength 0.4 / 0.7 / 1.0, probability 1.0, channel_skip 0.0.
- Трактовка: `rejected_wholly` по R60–R66; даже weak непригоден.
- `upper_bound_lowered`: false; `resend`: false; `admission_outcome`: rejected;
  `release_started`: false.

## Проба

- 21 кейс × 8 видео = 168 сравнений; 0 pass, 168 fail.
- `video_fingerprint_match`: 168; `audio_fingerprint_match`: 159.
- `audio_fingerprint_match` меньше 8 из 8: replace-medium 7/8,
  replace-strong 5/8, combo-replace-eq 3/8; у остальных 18 кейсов 8/8.
- `audio_replace` применён 8/8 во всех трёх значениях.
- Пропуски: `nyquist_exceeded` 3. QC: 168/168.

## Комбо

- 4 кейса × 8 видео = 32 сравнения; 0 pass, 32 fail.
- `audio_fingerprint_match`: 12; `video_fingerprint_match`: 32.
- `both_broken`: 0/32.
- `audio_broken` / `video_broken` / `both_broken`: solo 7/0/0,
  rotate-wobble 5/0/0, self-blur 2/0/0, all-video 6/0/0.
- QC: 32/32.

## Формат и размер

- Все значения: 1080x1920 (9:16), видео-трек не менялся.
- `S` = 3782355 B; `M` = 50000000 B; `L` = `min(M, 2 * S)` = 7564710 B.
- Фактический размер: weak 3613560 B, medium 3616296 B, strong 3621437 B.
- `ratio_to_source`: 0.955 / 0.956 / 0.957; `cap_hit`: false;
  `size_status`: passed; `oversize_deleted`: false.

## История и решение

- v0.3.0: `audio_replace` уже был rejected; артефакты v0.3.0 заморожены и не
  переписаны.
- `approved_family_ids`: []; `approved_profile_ids`: [].
- `release_status`: `skipped_rejected`; held-out не запускался, тег не
  создавался.
- В `FAMILIES`, `SLOT_OPTIONS`, слоты и профили `audio_replace` не
  добавляется; approval v0.4.0 не создаётся; повторная отправка альбома
  запрещена.
