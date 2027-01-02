---
name: effect-admission
description: Допуск нового эффекта или изменения диапазона параметров в production-профили через integrity-QC, визуальную лестницу, evidence и подтверждение пользователя.
---

# Допуск эффекта и диапазона

Скилл описывает единственный путь, которым новый эффект или изменённый
диапазон параметров попадает в generation-семейство профилей со статусом
`approved`. Ручное добавление в `FAMILIES` без стенда, evidence и
подтверждения пользователя запрещено; отдельного шага «править `FAMILIES`
руками» процесс не требует — admission-изменение вносится вместе с evidence и
approval. Изменение только текста навыка не запускает стенд.

## Когда применять

- новый эффект в `EFFECT_REGISTRY` или изменение его `*_min`/`*_max` и литеральных параметров;
- повышение семейства `candidate` → `approved`;
- добавление варианта в фиксированный слот профиля канала.

## Границы проверок

QC проверяет только техническую целостность: «видео не сломано». Порогов
визуального сходства, эталонных метрик и вердиктов по метрикам в admission
нет. Уникальность оценивает только локальный content-id: версия судьи,
failure codes, tune для проб и held-out для финального экзамена; результат
замера не подгоняется в admission. Визуальное качество оценивает только
пользователь: его вердикт важнее любых метрик, и отклонить эффект или QC без
показа видео нельзя.

## Судья уникальности — чёрный ящик

Локальный content-id — единственная планка уникальности и строго чёрный ящик
(black box).

- Запрещено читать, копировать и использовать исходники судьи, его пороги,
  веса, внутренние метрики, промежуточные значения и логику сравнения.
  Разрешён только запуск через `--judge-cmd` по CLI/JSON-контракту.
- Из замера берутся только pass/fail (`available`/`checked`/`passed`),
  failure codes `video_fingerprint_match` и `audio_fingerprint_match`,
  `judge_version`, `totals` и `failure_codes`. Scores, пороги и
  similarity-числа не читаются и не попадают в evidence, отчёты, матрицу
  пробы, summary и approval.
- Знания о реальном ContentID — только общие, не выведенные из чтения судьи,
  его кода или внутренностей.
- Эффекты, диапазоны и профили не подгоняются под внутренности судьи: решение
  принимается по факту pass/fail и вердикту пользователя. `judge_version`
  фиксируется в каждом замере; результаты разных версий не смешиваются.
- Провал судьи — факт для следующего круга, а не повод менять диапазон «на
  глаз» под судью и не admission-порог.

## Tune и held-out

- Tune-видео и `--split tune` — для проб, лестниц, итераций, spot-check,
  контроля и проверок admission. Все измерения до релиза идут только на tune.
- Held-out видео и `--split heldout` — один финальный экзамен на версию после
  admission/release. Held-out не участвует в probe, лестницах, sweep-кейсах и
  выборе опций; подгонка по held-out запрещена.
- После результатов held-out нельзя менять эффекты, диапазоны, слоты,
  `FAMILIES`, `SLOT_OPTIONS`, `PRODUCTION_PROFILES`, approval, summary и
  evidence этой версии.
- Повторный held-out на ту же версию при том же `judge_version` не делается:
  судья обновился (`judge_version` изменился) — это новый цикл, а не повод
  перемерить старую версию.

## Правило вердикта: верхний предел диапазона

Вердикт пользователя задаёт ВЕРХНИЙ ПРЕДЕЛ разрешённого диапазона, а не одно
значение и не минимальное принятое значение лестницы.

- Одобренный диапазон — `[допустимый минимум движка … одобренный максимум]`,
  обе границы включительно. Нижняя граница — минимум параметра по pydantic-схеме
  эффекта (`ge`), верхняя — проверенный пользователем предел.
- Всё ниже одобренного максимума в границах схемы разрешено и может
  сэмплироваться профилями. Значения выше максимума запрещены и структурно не
  попадают в `FAMILIES`, `SLOT_OPTIONS`, профили и admission.
- «Перебор» на значении `v` снижает верхний предел: `v` и более сильные
  значения исключаются; если пользователь назвал новый предел («предел
  визуально 3–4°» → `4.0`), он и становится максимумом. «Херня» — эффект в брак
  целиком, без повторного показа.
- «Ок» на слабом значении без явной границы задаёт верхний предел, равный
  этому значению; диапазон всё равно `[допустимый минимум движка … это
  значение]`, а не «ровно это значение».
- Явные исключения («только X», «кроме Y», точное одно значение) действуют
  только если пользователь назвал их отдельно; они фиксируются дословно.
  Без отдельного указания действует непрерывный диапазон до максимума.
- Правило общее для всех текущих и будущих approved-эффектов, включая циклы
  обновления судьи. Каждый новый вердикт переводится в диапазон до верхнего
  предела; `visual_approval` фиксирует диапазон, `upper_bound` и дословное
  сообщение. Слоты и профили получают диапазон, а не одно значение.
- Нарушение (одно значение, `min > max`, `max` выше одобренного, отсутствие
  диапазона/верхнего предела, противоречие лестнице) — `needs-decision`.

## Формат кадра 9:16

Выходной ролик всегда получает ровно один класс разрешения профиля/канала
(9:16): `full_hd_1080x1920` — 1080x1920, либо `hd_720x1280` — 720x1280.
Класс задаёт версионированный `resolution-class-v1` по `profile_id`, а не
исходник; перекос — в Full HD. Прежний формат Shorts `1080x1920` остаётся
классом большинства.

- Подгонка — scale-to-cover плюс центрированный crop; pad, letterbox,
  aspect fill и растяжение запрещены.
- Эффекты, меняющие соотношение сторон, формат или размер кадра, запрещены по
  умолчанию. Они допустимы только по явному запросу пользователя, дословно
  записанному в `visual_approval.messages`/`user_request`.
- Перед показом каждого эффекта/значения фактический ролик проверяется
  `ffprobe` на точную геометрию класса профиля (`1080x1920` или `720x1280`) и
  на `size < L` (раздел размера ниже). Значение с другим форматом помечается
  `rejected` (`format_check: "rejected"`, причина `format_changed`) и не
  показывается; эффект, меняющий формат у weak или у части значений,
  отклоняется целиком.
- Отклонённые format-changing эффекты фиксируются в
  `visual_approval.format_rejections`/summary с причиной и не входят в
  `FAMILIES`, `SLOT_OPTIONS`, профили и admission.
- `aspect_ratio_fill` отклонён пользователем 2026-12-27 (формат
  `1080x1600`/`1080x1300`/`1080x1080`), `pad` отклонён по формату
  (`1086x1926`/`1120x1960`/`1180x2020`); повторно не показывать.
- Ожидающие вердикта/замера эффекты не добавляются до вердикта.

## Политика размера

Внешний параметр `max_output_bytes` (`M`): целое число байт > 0, default
`50_000_000`, source `default`, при явной передаче — `external`. Движок
валидирует только положительное целое, не имеет верхнего предела и не
хардкодит 200 МБ.

- Внутренняя константа политики `K=2` наружу не выносится.
  `L = min(max_output_bytes, 2 * source_size_bytes)`.
- `S` — размер исходного mp4 (`size_source`), всегда исходник, никогда
  промежуточный рендер или препас. `S` `None`/`<=0` — fail closed
  (`output_size_unreadable`).
- Strict pass только `size < L`. `size == L` — `output_too_large`,
  `size is None`/`<=0` — `output_size_unreadable`; файл удалить, не отправлять
  и не публиковать.
- Отчёт содержит фактические `actual`, `S`, `M`, `L`, `ratio_to_source`
  (`actual / S`), source of `M` и `cap_hit` (`size * 100 >= 95 * L`).
- Cap hit сам по себе не fail; на одобренном/принятом эффекте он требует
  перепроверки tune pass/fail перед admission, а не считается нормой.
- Size-гейт выполняется до показа и публикации, вместе с предпроверкой кадра.

## SELF-BLUR

`pip_composite` в режиме `self_blur` — единственный принятый вариант
pip-композита для слота `overlay`.

- Только из того же видео: без внешнего ассета, `VIDEO_UNIQ_ENGINE_ASSET_ROOTS`,
  `--overlay-manifest`, `pip_dir` и без эффекта `overlay`;
  `pip_require_asset=false`.
- Foreground scale `0.85` — верхний предел силы; значения ниже `0.85`
  запрещены. Random zoom `1.10–1.30` и blur sigma `30.0–50.0` берутся из seed
  на копию.
- Показ — ровно один чистый альбом из 3 weak mp4 с разными seed (разные
  zoom/blur), `1080x1920`, каждый `size < L`; предпроверка кадров, формата и
  размера до отправки. Это исключение из правила «3 значения
  weak/medium/strong» для solo-лестниц.
- Старый asset-based `pip`/`split_screen` и альбом `1938` — INVALID/rejected:
  не показывать повторно, не принимать, значения `0.55`/`0.1` не входят в
  диапазон.
- Вердикт — верхний предел (раздел выше). «Ок» → `family/pip-composite` в
  слоте `overlay` с диапазонами scale `[0.85…0.85]`, zoom `[1.10…1.30]`,
  blur `[30.0…50.0]` (или названные пользователем границы; scale не ниже
  `0.85`) и `upper_bound 0.85` по силе. «Перебор» на `0.85`/альбоме или
  «херня» → rejected, семейства нет. Нет вердикта/противоречие/границы вне
  схемы → `needs-decision`, вердикт не выдумывать.

## Политика v0.5.0–v0.7.0: pass судьи не блокирует

Решение пользователя 2026-12-30: провал судьи не останавливает цикл.
Одобренные эффекты накапливаются и вливаются версия за версией, пока
content-id не будет обойдён. `both_fingerprints_broken=false`, `passed=0` и
`failed>0` фиксируются честно в combo/evidence/summary/approval и не являются
причиной `needs-decision`; `no_candidate` в tune-пробе не отменяет явно
одобренное значение. `needs-decision` остаётся только для отсутствующего,
неоднозначного или противоречивого вердикта пользователя и противоречивых
данных approval. Подгонка эффектов, диапазонов и профилей под судью
запрещена. Новый default approval — `calibration/approvals/v0.8.0.json`;
исторические `v0.1.0`–`v0.7.0` доступны только через явный `--approvals`.

- Одобренный видео-рычаг: `family/cascade-all-no-edge` без `edge_detect`,
  `brightness` <= 1.18, `rotate` <= 4.0, `rotation_wobble` <= 2.0,
  SELF-BLUR scale 0.85 / zoom 1.10–1.30 / blur 30–50, без ассетов;
  слот `microgeometry`.
- B `family/audio-modulation`: только weak, depth <= 0.2, rate <= 4.0 Гц,
  echo_decay <= 0.1, reverb_room <= 0.15, compression_ratio <= 2.5;
  medium/strong не одобрены. Слот `audio`.
- C `family/audio-quiet-bed`: strong mix 25%, `audio_quiet_bed_level` в
  `[0.10, 0.25]`, верхний предел 0.25. Слот `audio`; B и C — альтернативы
  одного слота и вместе не комбинируются.
- A `audio_time_warp` отвергнут целиком и в approved-опции не входит, хотя
  эффект остаётся зарегистрированным в каталоге.
- `edge_detect`, `audio_replace`, `audio_noise`, шум/шипение и замена дорожки
  в approved-семействах и слотах отсутствуют.

### v0.6.0: чистые аудио-эффекты и совместное B+C

- `family/audio-chorus`: strong approved; depth `[0.1, 0.6]`, mix
  `[0.1, 0.45]`, rate 1.0 Гц и delay 15 мс закреплены по показанному strong.
- `family/audio-flanger`: strong approved; depth `[0.1, 0.6]`, feedback
  `[0.0, 0.5]`, mix `[0.1, 0.45]`, rate 0.5 Гц и delay 3 мс закреплены.
- `family/audio-compression`: strong approved; threshold `-24…-5` дБ
  (сильнее `-24` запрещено), ratio `[1.5, 5.0]`, attack `[5, 50]` мс,
  release `[60, 400]` мс, makeup `[0, 4.0]` дБ.
- `family/audio-modulation-quiet-bed`: B weak закреплён (depth 0.2, rate
  4.0 Гц, echo_decay 0.1, reverb_room 0.15, compression_ratio 2.5), C
  `[0.10, 0.25]`; альтернатива слота `audio`, отдельные B и C сохраняются.
- Все три новых эффекта и совместное семейство — альтернативы слота `audio`;
  combined-профили видео + эффект и видео + B + C без overlay и без ассетов.
- Combo tune v0.6.0: 40 сравнений, `passed=0`, `failed=40`,
  `both_fingerprints_broken=false` — честный факт, не блокирует admission.

### v0.7.0: чистый эквалайзер, стерео-расширение и комнатный реверб

- `family/audio-eq-tilt`: strong approved (альбом 1978); tilt
  `[-6.0, 6.0]` дБ, pivot 1000 Гц закреплён, mix `[0.1, 1.0]`; верхний предел —
  показанный strong, выше него не входить.
- `family/audio-stereo-expand`: strong approved (альбом 1983); width
  `[0.0, 0.6]`, mix `[0.1, 0.5]`, верхний предел strong.
- `family/audio-room-reverb`: strong approved (альбом 1986); decay
  `[0.1, 0.6]`, pre-delay 45 мс закреплён, mix `[0.1, 0.4]`, верхний предел
  strong.
- `family/audio-chorus-flanger-compression-modulation-quiet-bed`: chorus
  strong + flanger strong + compression strong (диапазоны v0.6.0 до strong),
  B weak закреплён, C `[0.10, 0.25]`; допущено по валидному combo-tune
  v0.7.0. Все новые варианты — альтернативы слота `audio`, отдельные
  семейства сохраняются.
- Combo tune v0.7.0: 48 сравнений, `passed=0`, `failed=48`,
  `both_fingerprints_broken=false`, QC 48/48 — честный факт, не блокирует
  admission. Новый default approval — `calibration/approvals/v0.7.0.json`.
- Combined-профили видео + каждый новый эффект и видео + пять аудио-эффектов
  без overlay и без ассетов.

### v0.8.0: чистые метаданные и класс разрешения

- Чистые метаданные везде: основной рендер, DCT extract, DCT pre-pass и
  финальный файл используют `-map_metadata -1`, `-map_metadata:s -1`,
  `-map_chapters -1`, `rotate=0`, `-fflags +bitexact`, `-flags:v +bitexact` и
  аудио-флаг `-flags:a +bitexact`. Теги/главы/stream tags/display matrix
  источника не копируются; структурные поля контейнера и собственное имя
  компрессора движка источником не являются и значений источника не несут.
- Поворот применяется один раз по display-ориентации источника; `rotate=0` и
  очистка side data не дают двойного вращения; fps/VFR/длительность/аудио не
  меняются (`fps_policy = source_unchanged`), устройства вне scope.
- Класс разрешения — атрибут профиля/канала, не семейства/эффекта. Версия
  `resolution-class-v1`, фиксированная соль, `sha256(salt + profile_id)`,
  3 бакета, HD-бакет 2, Full HD-бакеты 0/1; перекос `full_hd_majority`.
- Классов ровно два: `full_hd_1080x1920` (1080x1920, 9:16) и `hd_720x1280`
  (720x1280, 9:16). 4K/540x960/1440x2560 и иные классы не добавляются.
- Один и тот же `profile_id`, включая `channel/<id>`, всегда даёт один и тот
  же класс; золотые значения фиксируют все 40 approved профилей и
  представителей channel-профилей. Смена соли/формулы/порога/версии возможна
  только новой версией и новым approval.
- Класс и версия маппинга входят в canonical профиль и `recipe_version`, seed
  зависит от `recipe_version`; маппинг не зависит от исходника, его размера,
  поворота или fps.
- Подгонка — scale-to-cover + центрированный crop без pad; QC проверяет
  `expected_geometry` класса; source 720/1080/240x320 rotated/16:9 дают ровно
  целевой кадр; `validate_source` разрешает odd source только при
  нормализации геометрии.
- Пользователь 2027-01-02 сказал «Go» и дословно согласовал чистые метаданные,
  ровно два класса и перекос в Full HD. Отдельный альбом
  weak/medium/strong не требовался: у класса нет лестницы силы,
  `album.required=false`; фиктивный показ/вердикт не создаётся.
- Новых эффектов/семейств/профилей/слотов нет: 29 approved семейств, 40
  профилей (38 non-overlay + 2 overlay), 68 эффектов, 9 слотов; `FAMILIES`,
  `ProfileFamily`, `SLOT_OPTIONS`, `CHANNEL_SLOTS`, `PRODUCTION_PROFILES` не
  переписаны. v0.1.0–v0.7.0 остаются frozen и доступны через `--approvals`;
  production использует только approved, candidate — через
  `allow_candidates=True`. Pass судьи не блокирует admission.

## История отказов

- **v0.8.0, чистые метаданные и класс разрешения** — пользователь сказал «Go»
  2027-01-02 и дословно согласовал оба пункта: «Короче, предлагаешь чистые
  метаданные, да...»; «...в рамках одного канала нелогичнее ли делать одно и то
  же разрешение, вне зависимости от того, какой исходник?»; «...тогда будут
  ролики либо HD, либо Full HD, да, то есть два варианта будет.»; «Full HD
  обычно чаще всего в 1080, да, экспортируют люди.»; «...устройство мы же решили
  не делать. А FPS тоже ничего не трогаем...». Альбом weak/medium/strong не
  требовался и не выдумывался. Новый default approval — v0.8.0; v0.5.0–v0.7.0
  frozen, 29/40/68/9 сохранены, pass судьи не блокирует admission.
  `audio_time_warp`, `edge_detect`, `audio_replace` и `audio_noise` не
  возвращаются.
- **v0.7.0, чистые аудио-эффекты** — `audio_eq_tilt` показан альбомом `1978`,
  вердикт «Он несколько эффектов не прислал в телегу, одобряя всё по самому
  сильному.» и уточнение «Там ничего не выдумывай. Всё только по моему
  одобрению...»; `audio_stereo_expand` — альбом `1983`, «Он мне в телегу сейчас
  прислал, одобряю самый сильный вариант.»; `audio_room_reverb` — альбом
  `1986`, «Одобряю по самому сильному.». Одобрен strong каждого альбома, выше
  strong запрещено; действует правило «Там ничего не выдумывай. Всё только по
  моему одобрению. Если он что-то мне не прислал, не надо это одобрять. Что я
  не знаю, правильно ли ты меня понимаешь или нет. Я сказал, по самому
  сильному одобряем то, что он мне прислал в Телеграм.»; combo-tune v0.7.0:
  `both_fingerprints_broken=false`,
  `passed=0`, `failed=48` — честный факт, не блокирует admission. Тогдашний
  default approval v0.7.0. `audio_time_warp`, `edge_detect`, `audio_replace`
  и `audio_noise` не возвращаются.
- **v0.6.0, чистые аудио-эффекты** — `audio_chorus` показан альбомом `1966`,
  вердикт «Одобряю самый сильный» и уточнение «слабее и равные strong
  допустимы»; `audio_flanger` — альбом `1969`, «Одобряю самый жёсткий»;
  `audio_compression` — альбом `1972`, «Одобряю самый сильный». Верхние
  пределы — показанные strong-значения, выше них не входить. Joint B weak +
  C 0.25 одобрен по сохранённым вердиктам v0.5.0; combo-tune v0.6.0:
  `both_fingerprints_broken=false`, `passed=0`, `failed=40` — честный факт,
  не блокирует admission. Новый default approval — v0.6.0.
- **v0.5.0, видео и аудио рычаги** — видео `cascade-all-no-edge` и
  `brightness` <= 1.18 одобрены ранее, `edge_detect` отвергнут целиком по
  показанному альбому. A `audio_time_warp` отвергнут целиком («Текущий эффект
  отклоняю целиком. Давай следующее.»), PR #124 закрыт, issue #116 закрыт,
  значения 1.0/0.25/0.50/0.80 исключены. B `audio_modulation` одобрен только
  weak («Одобряю самый слабый.»), PR #127 merged; tune-проба
  `no_candidate` зафиксирована честно. C `audio_quiet_bed` одобрен strong 25%
  («Одобряю самый сильный.»), merged `1d50967`, верхний предел 0.25. Combo
  tune: `both_fingerprints_broken=false`, `passed=0`, `failed=16` — честный
  факт, не блокирует admission/release. Новый default approval — v0.5.0.
- **v0.4.0, `audio_replace`** — rejected по вердикту пользователя 2026-12-28
  (Telegram-альбом `1945`, review clip `voice/53_02_04`, дословно: «ничего не
  слышно, даже на самой слабой версии, слишком сильный шум»). Слабейшее
  значение лестницы (`strength 0.4`) тоже непригодно, поэтому эффект
  отклонён целиком по правилам верхнего предела: верхний предел не снижается,
  в `FAMILIES`/`SLOT_OPTIONS`/слоты/профили не добавляется, approval v0.4.0
  не создаётся, release/held-out не запускаются. Повторно не показывать.
  Прежние правила (чёрный ящик, tune/held-out, слоты, 9:16, размер, верхний
  предел, SELF-BLUR) сохраняются.

## Цикл при обновлении судьи

Обновление судьи (изменился `judge_version`) запускает новый круг; результаты
другого `judge_version` с новыми не смешиваются.

1. Перемерить probe и лестницы на tune под новой версией (`--split tune`,
   версия зафиксирована в отчёте).
2. По матрице pass/fail и failure codes усилить лестницы и опции: для текущего
   компактного плана — ровно 3 значения weak/medium/strong на одном
   `review_clip`; контроль всех слотов не рендерится.
3. Показать результат пользователю (Telegram-альбом с подписями) и получить
   вердикт.
4. Только после вердикта — admission семейства/диапазона в слот и
   `visual_approval` в approval.
5. Релиз версии и один held-out замер.

Если проба и лестницы не дали bypass («не пробили»), фиксируются матрица и
факты, admission не выдумывается. Следующий круг начинается с новой пробы и
новых лестниц, а не с ручной правки admission, `FAMILIES` или `SLOT_OPTIONS`.
Порядок «проба → лестницы → визуальный вердикт → admission → релиз + held-out»
не обходится и повторяется для каждой новой версии судьи.

## Фиксированные слоты профиля канала

Порядок и названия слотов — из
`src/video_uniq_engine/render/channel_profiles.py` (`CHANNEL_SLOTS`):

```python
CHANNEL_SLOTS = (
    "color",
    "grain",
    "microgeometry",
    "overlay",
    "audio",
    "segment_speed",
    "speed",
    "frame_repeat",
    "encoding",
)
```

`SLOT_OPTIONS` содержит только approved id из `FAMILIES`; текущее состояние
(источник истины — код):

| Слот | Варианты |
| --- | --- |
| `color` | `family/color`, `family/color-grade` |
| `grain` | `family/grain` |
| `microgeometry` | `family/microgeometry`, `family/rotate`, `family/rotation-wobble`, `family/cascade-all-no-edge` |
| `overlay` | `family/overlay-max`, `family/pip-composite` |
| `audio` | `family/audio`, `family/audio-rate`, `family/audio-midrange-echo`, `family/audio-modulation`, `family/audio-quiet-bed`, `family/audio-chorus`, `family/audio-flanger`, `family/audio-compression`, `family/audio-modulation-quiet-bed`, `family/audio-eq-tilt`, `family/audio-stereo-expand`, `family/audio-room-reverb`, `family/audio-chorus-flanger-compression-modulation-quiet-bed` |
| `segment_speed` | `family/segment-speed` |
| `speed` | `family/speed` |
| `frame_repeat` | `family/frame-repeat` |
| `encoding` | `family/encoding` |

Правила слотов:

- один approved-вариант (семейство) на слот или неявное «ничего» (`nothing`);
  семейство может содержать 1+ эффектов;
- никаких category-if правил в коде и автоматических комбинаций сверх
  фиксированных слотов;
- комбинация — только выбор вариантов из разных слотов; альтернативы одного
  слота (`family/color`/`family/color-grade`, варианты `audio`) никогда не
  комбинируются;
- новый вариант попадает в слот только после полного admission; до этого он
  остаётся `candidate` и в `SLOT_OPTIONS` отсутствует;
- `SLOT_OPTIONS` не должен ссылаться на unapproved семейство: сборка падает с
  `invalid_job`.

Временной порядок стадий: `segment_speed` → `speed` → `frame_repeat`.
`segment_speed` всегда раньше `speed`/`frame_repeat`; `speed` и
`frame_repeat` могут комбинироваться, а `segment_speed` + `frame_repeat` —
отдельные стадии с `segment_speed` первой. Поздний duration-changing stage
отклоняется планировщиком.

### Сборка профиля канала

`assemble_channel_profile(channel_id)` детерминированно выбирает по SHA-256
от `channel_id:slot` один вариант на слот или `nothing` в порядке
`CHANNEL_SLOTS`. Профиль канала имеет внутренний id `channel/<channel_id>` и
не является публичным namespace; диапазоны под `channel_id` не сужаются,
per-copy значения приходят из seed, производного от
`(channel_id, source_id, copy_index 0..2)`, а набор семейств канала один для
всех копий. Profile id никогда не пишется в mp4; content-id и baseline
получают только пути original/candidate, без profile id и рецепта.

Учёт «≤3 копии на источник» и «2 видео в день на канал» ведёт Content Factory, а не движок.

Исторические legacy combo-семейства v0.1 (`family/color-grain`,
`family/microgeometry-encoding`, `family/color-grain-audio`) — только
замороженные данные v0.1. В слоты они не входят; новые combo-варианты не
добавляются, комбинация собирается выбором вариантов из разных слотов.

## Процесс

1. **Регистрация эффекта.** Реализация, модель параметров, регистрация в
   `effects/registry.py`; `build_profile` отклоняет неизвестное/вне контракта.
2. **Соло-свип под integrity-QC.** Tune-ролики `voice` и `music`, `report.ok`,
   отсутствие integrity-`failures`, overlay-результат, детерминизм и
   контактные листы; провалы сохраняются с rerun-спецификациями.
3. **Слепая проба на tune.** Сильные неиспользованные эффекты, комбо и
   max-контроль, один прогон content-id чёрным ящиком; результат — матрица
   pass/fail и failure codes по видео и звуку, без scores.
4. **Границы, бюджет и range validation.** Рабочие границы по соло-свипу и
   безопасный запас на худший ролик/категорию; конечные допустимые диапазоны в
   `ProfileFamily(status="candidate")`. Для v0.2 `budget` = `0.0` с
   пояснением, что это совместимость схемы, а не порог искажений; поле
   остаётся конечным и неотрицательным.
5. **Визуальная лестница.** Для текущего компактного плана — ровно 3 значения
   weak/medium/strong на одном `review_clip` (`voice/53_02_04`), явный вердикт
   пользователя (верхний предел диапазона) и запись `visual_approval`.
6. **Контроль всех слотов не рендерится.** `control-max-slots` отклонён
   пользователем («херня»); комбинации собираются только из эффектов,
   одобренных по отдельности, на уровне слотов.
7. **Явное подтверждение и approval.** Без явного подтверждения `approved` не
   выставляется и approval не пишется; неоднозначный ответ — `needs-decision`.
8. **Approved-семейство с evidence.** Отчёт в `calibration/reports/`;
   `ProfileFamily` (`FAMILIES`): `approved`, непустой `effects`, относительный
   `evidence`, конечный `budget` >= 0; gate `profile_families.py` отклоняет
   approved без evidence/с пустым `effects`. В approval — существующие ключи,
   `visual_approval` и хэши `summary.json`/`summary.md`.
9. **Тесты и CI.** Unit/integration на генерацию и рендер с фикстурой
   семейства; детерминизм `profile_id`, `profile_not_calibrated` для
   candidate-only, неизменность явных профилей, сборка `channel/<channel_id>`.

## Визуальная лестница

Лестница обязательна для каждого нового эффекта, семейства и изменения
диапазона до admission.

- Для текущего компактного плана v0.3.0 — ровно 3 значения weak/medium/strong
  на одном `review_clip: voice/53_02_04`; максимум `3 × число solo` роликов.
- Один `CalibrationCase` на одно значение, `attempts: [0]`; для range-параметра
  фиксировать endpoint через `*_min = *_max = value`, остальные параметры —
  кандидатные значения по умолчанию. Для range-эффекта обязательны чистый
  минимум, чистый максимум и промежуточное значение.
- Соло-эффекты показываются лестницей. Комбинации не рендерятся как отдельные
  кандидаты: они собираются только на уровне слотов из approved-опций разных
  слотов. Контроль всех слотов и combo-кандидаты в слот не добавляются.
- Конфликтующие пары одного слота не показываются и не комбинируются.
- Overlay-лестница с эффектом `overlay` требует `--overlay-manifest` и
  `VIDEO_UNIQ_ENGINE_ASSET_ROOTS`. SELF-BLUR `pip_composite` работает без
  ассетов и манифеста (раздел SELF-BLUR). При `overlay_probability < 1` допустим
  `probability_skip`; для max ожидается `apply`. В approval/evidence
  фиксируются case id и результат применения, без абсолютных путей.

Проверки свипа: `report.ok`, отсутствие integrity-`failures`, для overlay —
`decision`/`asset_id`/`manifest_sha256`, детерминизм повторного прогона и
просмотр контактных листов. Метрики сходства и визуальные пороги не
используются. Content-id запускается отдельно как судья уникальности и не
превращается в admission-порог.

### Показ и вердикт

Альбом отправляется пользователю во внешний Telegram с подписью на каждое
значение: эффект/семейство, слот, значение/диапазон, `review_clip` и case id.
Пользователь отвечает явно в формате «ок / перебор / херня» или
корректировкой:

- «ок» — значение/диапазон принят;
- «перебор» — слишком сильное значение или эффект отклонён: не включать и не
  превышать;
- «херня» — эффект/значение отклонён;
- корректировка записывается дословно и переводится в принятый диапазон;
  неоднозначность или неполнота — `needs-decision`.

Принятый диапазон — `[допустимый минимум движка … одобренный максимум]`;
самое сильное принятое значение или явно названная граница задаёт верхний
предел, а не единственное значение. Значения выше максимума и отклонённые
значения исключаются. Если не принято ни одно значение, эффект отклоняется или
готовится более слабая лестница; approval не создаётся. «Перебор» уже на
минимуме — тот же исход; утверждать непоказанное значение нельзя.

## Запись visual_approval

Approval-файл `calibration/approvals/<version>.json` сохраняет существующие
ключи (`schema_version`, `version`, `status`, `approver`, `date`,
`confirmation`, `report`, `report_sha256`, `report_markdown`,
`report_markdown_sha256`, `approved_family_ids`, `approved_profile_ids`) и
добавляет объект `visual_approval`:

```json
{
  "visual_approval": {
    "date": "2026-12-27",
    "messages": ["дословное сообщение пользователя с вердиктом"],
    "range_semantics": {
      "verdict": "upper_bound",
      "range": "[engine_min, approved_max]",
      "below_allowed": true,
      "above_forbidden": true,
      "perebor": "lowers_upper_bound",
      "hernya": "rejects_effect",
      "exceptions": "only_if_user_names_separately",
      "applies_to": "all_current_and_future_effects_including_judge_update_cycles"
    },
    "frame_format": {"width": 1080, "height": 1920, "aspect": "9:16"},
    "ladders": [{
      "family_id": "family/segment-speed",
      "effect": "segment_speed",
      "slot": "segment_speed",
      "review_clip": "voice/53_02_04",
      "frame_format": "1080x1920",
      "format_check": "passed",
      "values": [
        {"case_id": "ladder-segment-speed-090", "label": "weak", "params": {"factor_min": 0.90, "factor_max": 0.90}, "verdict": "ок"},
        {"case_id": "ladder-segment-speed-100", "label": "medium", "params": {"factor_min": 1.00, "factor_max": 1.00}, "verdict": "ок"},
        {"case_id": "ladder-segment-speed-110", "label": "strong", "params": {"factor_min": 1.10, "factor_max": 1.10}, "verdict": "перебор"}
      ],
      "accepted": {"factor_min": 0.90, "factor_max": 1.00},
      "upper_bound": 1.00,
      "verdict": "дословный вердикт по лестнице",
      "screen_check": "passed",
      "size_check": {"status": "passed", "cap_hit": false}
    }],
    "control": {
      "case_id": "control-max-slots",
      "status": "rejected_by_user",
      "verdict": "херня",
      "rendered": false,
      "shown": false,
      "date": "2026-12-27",
      "message": "дословное сообщение пользователя"
    }
  }
}
```

Правила записи:

- `date` — ISO-дата фактического подтверждения; `messages` — дословные
  сообщения/вердикты пользователя, без пересказа;
- `range_semantics` и `frame_format` — общее правило верхнего предела и
  формат 9:16 (разделы выше);
- `ladders` — по объекту на лестницу: `family_id`/`effect`, `slot`, `values`
  (ровно 3 значения weak/medium/strong для solo; 3 weak mp4 с разными seed для
  SELF-BLUR), `review_clip`, `frame_format`, `format_check`, `accepted`
  (диапазон `[engine_min, approved_max]`), `upper_bound`, `verdict`,
  `screen_check`, `size_check`; `accepted` совпадает с фактическими
  ranges/params семейства;
- `format_rejections` — отклонённые format-changing эффекты с причиной,
  статусом (`rejected_by_user`/`rejected_format`), датой и `shown`;
- `size_policy`/`size_rejections`/`size_checks` — те же size-поля, что в
  summary/evidence;
- `control` — фиксация отказа от `control-max-slots`: `rejected_by_user`,
  `verdict`, `rendered: false`, `shown: false`, `date`, `message`;
- метрики сходства и визуальные пороги в approval не записываются; approval
  без `visual_approval` или без явного подтверждения пользователя не
  считается approved;
- approval v0.1.0/v0.2.0/v0.3.0 не изменяются; для v0.3.0, v0.5.0, v0.6.0,
  v0.7.0 и v0.8.0 используются отдельные файлы
  `calibration/approvals/v0.3.0.json`, `calibration/approvals/v0.5.0.json`,
  `calibration/approvals/v0.6.0.json`, `calibration/approvals/v0.7.0.json` и
  `calibration/approvals/v0.8.0.json`; default указывает на v0.8.0, старые
  доступны через явный `--approvals`.
- v0.8.0 approval дополнительно фиксирует `resolution_class` (версия, соль,
  алгоритм, порог, два класса, перекос, золотые значения, recipe versions) и
  `metadata_policy` (strip тегов/глав/stream tags, rotation, fps, device) без
  выдуманного альбома; отсутствие подтверждения — `needs-decision`.

## Граничные случаи

- **Частичное подтверждение.** Диапазон ограничен самым сильным принятым
  значением; отклонённые исключены; сообщения и вердикты — дословно.
- **«Перебор» на минимуме.** Эффект отклоняется или показывается более слабая
  лестница; непоказанное значение не утверждается, вердикт фиксируется.
- **Range-эффект.** Чистые min/max — отдельные endpoint-кейсы; промежуточные
  значения обязательны.
- **Overlay.** Лестница с эффектом `overlay` требует манифест и
  `VIDEO_UNIQ_ENGINE_ASSET_ROOTS`; SELF-BLUR `pip_composite` — без ассетов и
  манифеста. `probability_skip` только при вероятности меньше 1, для max
  ожидается `apply`.
- **Комбинации.** `control-max-slots` отклонён пользователем и не рендерится;
  комбинации собираются только из approved-опций разных слотов; конфликтующие
  пары одного слота не показываются.
- **Размер и формат.** Значение с `size >= L`/нечитаемым размером или с чужим
  форматом кадра не показывается и не принимается; oversize-файл удаляется.
  Cap hit на принятом эффекте требует перепроверки tune pass/fail.
- **SELF-BLUR.** Старый asset-based pip/album 1938 INVALID; без показа 3 weak
  альбома и вердикта `family/pip-composite` не добавляется.
- **Неоднозначное подтверждение.** Нет даты, явного вердикта или ответ не
  относится к конкретной лестнице — `visual_approval` не заполняется,
  admission возвращает `needs-decision`; старое «всё одобряю» без контекста
  подтверждением не является.
- **Не пробили.** Матрица pass/fail зафиксирована, admission не выдумывается;
  следующий круг — новая проба и новые лестницы.
- **Пересечение с qc-WO.** Удалённые проверки не возвращаются; QC остаётся
  integrity-only.

## Чеклист команд

```bash
# 1. Корпус и smoke-кейс
uv run python -m video_uniq_engine.calibration verify \
  --manifest calibration/corpus/manifest.json \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}"

# 2. Лестница: cases-файл с одним CalibrationCase на значение, только tune
uv run python -m video_uniq_engine.calibration sweep \
  --manifest calibration/corpus/manifest.json --split tune \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}" \
  --cases "<ladder-cases.json>" --output-dir "<new-output-dir>"
# Для overlay: --overlay-manifest "<overlay-manifest.json>" и VIDEO_UNIQ_ENGINE_ASSET_ROOTS

# 3. Финальный held-out — один раз на версию, после admission
uv run python -m video_uniq_engine.calibration baseline \
  --manifest calibration/corpus/manifest.json --split heldout \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}" \
  --approvals calibration/approvals/<version>.json \
  --output-dir "<new-output-dir>"

# 4. Профили, генератор и контракт рендера
uv run pytest tests/unit/render tests/unit/cli -q --no-cov
uv run pytest tests/integration/render/test_production_contract.py -q --no-cov
uv run pytest -m live tests/integration/calibration -q --no-cov

# 5. Гейт репозитория и CI
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

## Обязательные артефакты и инварианты

- `report.json`/`report.md` свипа, контактные листы (`contact_sheets/`),
  integrity-проверки и размеры; ни один провал не удаляется. Каждый провал
  сохранён в `failures/` с `failure.json` и `rerun-case.json`, чтобы ошибка
  воспроизводилась одной командой стенда.
- Матрица пробы: pass/fail по парам и failure codes (`video_fingerprint_match`,
  `audio_fingerprint_match`), `judge_version`; без scores и порогов.
- Итоговый evidence лежит в `calibration/reports/` и указан в
  `ProfileFamily.evidence`; без него `approved` невозможен.
- Approval содержит хэши `summary.json` и `summary.md`, относительные пути и
  `visual_approval`; отсутствие подтверждения — `needs-decision`.
- Изменение диапазона или эффекта проходит процесс заново: старые evidence не
  переносятся молча; при смене `judge_version` замеры и лестницы перемеряются.
- `FAMILIES`, `SLOT_OPTIONS`, approvals, summary, evidence и case JSON не
  редактируются вручную в обход admission.

## Самопроверка навыка

- Названия и порядок слотов совпадают с `CHANNEL_SLOTS` и `SLOT_OPTIONS` в
  `src/video_uniq_engine/render/channel_profiles.py`.
- Поля `visual_approval` (`date`, `messages`, `range_semantics`, `frame_format`,
  `ladders`, `format_rejections`, `size_policy`/`size_rejections`/`size_checks`,
  `control`) совпадают с admission-контрактом; формат вердикта — «ок / перебор /
  херня»; `control` фиксирует отказ от `control-max-slots`.
- Судья описан как чёрный ящик: только pass/fail, failure codes и
  `judge_version`; tune отделён от held-out; цикл обновления судьи на месте;
  формулировки не противоречат integrity-only QC.
- В навыке есть правило верхнего предела/диапазона, правило 9:16 с двумя
  классами (`1080x1920` и `720x1280`), политика размера `max_output_bytes` +
  `L = min(M, 2*S)` и правила SELF-BLUR (no asset, scale `0.85` upper bound,
  3 weak mp4, album 1938 INVALID); similarity/порогов судьи нет.
- История v0.8.0 на месте: чистые метаданные во всех путях, класс разрешения
  `resolution-class-v1` (два класса, перекос Full HD, золотые значения,
  scale-to-cover без pad), подтверждение 2027-01-02, альбом не требовался,
  default approval v0.8.0, v0.1–v0.7 frozen, 29/40/68/9.
- История v0.7.0 на месте: `audio_eq_tilt` strong (альбом 1978),
  `audio_stereo_expand` strong (1983), `audio_room_reverb` strong (1986),
  joint chorus/flanger/compression strong + B weak + C 0.25, combo-факты
  честные, default approval по состоянию на v0.7.0. История v0.6.0 сохранена:
  `audio_chorus` strong (альбом 1966), `audio_flanger`
  strong (1969), `audio_compression` strong (1972), joint B weak + C 0.25,
  combo-факты честные. История v0.5.0 сохранена:
  видео `cascade-all-no-edge`/`brightness` <= 1.18, A `audio_time_warp`
  rejected (PR #124 closed), B `audio_modulation` weak (PR #127 merged),
  C `audio_quiet_bed` strong 25% (#128 merged), политика «pass судьи не
  блокирует».
