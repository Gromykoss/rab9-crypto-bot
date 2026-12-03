# RAB9 — Хронология

## 03.12.2026 — честный период сравнения в алертах token_watch

- **05:54–06:00**: после вопроса владельца «MARS — следишь?» разобрал свежий алерт 05:50. В нём было «сутки назад: $64.6 тыс.», хотя первый тик по MARS снят в 04:45 — истории 65 минут, а не сутки.
- **Причина:** `_snap_ago()` при нехватке истории возвращает самый старый тик, а подписи «за сутки» / «сутки назад» / «от суточного максимума» были зашиты строками.
- **Исправление:** добавлены `_span_h()` и `_period_label()` — подпись берётся из фактического возраста опорного тика («за 60 мин», «70 мин назад», «6,2 ч», от 23,4 ч — «сутки»); пик ликвидности подписан реальным окном наблюдения. Пороги не менялись.
- **Проверка:** `tests/test_token_watch.py` — 29 тестов, весь набор 239 passed; живой прогон по API для MARS даёт «за 60 мин» и «70 мин назад» вместо «сутки назад».

## 03.12.2026 — MARS взят в наблюдение; у молодых токенов отключён ложный «всплеск объёма»

- **04:41 UTC** — указание владельца: «mars».
- **Что за токен:** MARS (`DunXr…pump`), запуск 03.12 около 04:00 UTC. Капитализация $712 тыс., ликвидность $63 тыс. (LP заблокирован на 100 %, pumpswap), объём $1,7 млн, 27 840 сделок (17 028 покупок / 10 812 продаж), 4 644 держателя, топ-10 17,8% — шесть кошельков по ~1,8%, creator пуст, инсайдерских связей нет, mint/freeze отозваны. RugCheck 1/100 (высшая оценка). Сайт marscoinmeme.site, X @MarsCoinMemeSOL.
- **Решение:** добавлен в `TOKENS` и `VOLUME_WATCH`; порог по объёму для него не задаём — используется общая формула (`3× медианы`).

### Исправление: ложный «всплеск объёма» у новых токенов

- **Проблема.** Для MARS (возраст ~45 минут) старый код выдавал событие «всплеск объёма» с превышением ×24, потому что для новых токенов сравнение идёт не с их реальной историей. На деле это был обычный объём запуска — ложный сигнал.
- **Что сделано:**
  - В `fetch_dex()` добавлено поле `created_ms` (минимум `pairCreatedAt` по чистым парам).
  - Введён порог `MIN_HISTORY_H = 6 ч`: молодому токену событие «всплеск объёма» не считается, пока не накопится история.
  - Тест: `_age_h` возвращает возраст из `created_ms`, у пула 45 минут он меньше порога 6 ч, при отсутствии поля — None (проверку не применяем).
- **Проверка:** 237 тестов зелёные. Прогон с чистой историей даёт только «взят под наблюдение» и дневную сводку, без ложного всплеска.
- **Ограничение:** на токене возрастом менее 6 часов объёмный сигнал молчит — это осознанно; при желании порог можно снизить до 3 часов.

## 03.12.2026 — DEX-витрины: потолок капитализации $3 млн

- **03:45 UTC** — прямое указание владельца после сводки, где были SI ($18,01 млн) и Bonk ($186,46 млн): «нужно снизить капитализацию не выше 3 млн».
- **Что замерил на живой выдаче перед правкой:** в топе трендов 8 пулов из 20 с капой ≤$3 млн, но ликвидность у всех $6–95 тыс. — прежний порог $150 тыс. отсекал их целиком, и один только потолок капы оставил бы витрину пустой. В новых пулах GeckoTerminal капу не отдаёт вовсе (null в 20 из 20), поэтому «не выше 3 млн» там проверить нечем.
- **Что сделано (`scripts/dex_trend_watch.py`):** `MC_MAX_USD = 3 000 000` для обеих витрин; у трендов порог ликвидности $150→60 тыс. и объёма $1→0,3 млн (иначе ни один малый пул не проходит), добавлен порог 300 живых трейдеров, если API отдаёт поле; у новых пулов капа добирается из DexScreener `/latest/dex/pairs/solana/{pool}` с кэшем 2 ч, не разрешилась — запись не показываем (условие проверить нельзя).
- **Проверка:** 234 теста зелёные (+3 на капу: граница ровно $3 млн проходит, SI и Bonk отсекаются, неизвестная капа не показывается); живой прогон: из 20 трендов прошли 2 — Jellykit (капа $597 тыс., ликвидность $71 тыс., объём $5,63 млн, 14 123 трейдера) и Warren ($571 тыс., $91 тыс., $4,42 млн, 13 440); новых пулов 0 из 20 — все моложе 30 минут.
- **Найдено при проверке:** тик 04:00 нашёл Jellykit и Warren, но они попали в часовой кулдаун и были помечены прочитанными — в чат не ушли и больше не вернулись бы. Исправлено: находка откладывается (`pending`, TTL 2 ч, до 10 записей) и показывается следующим тиком один раз; тест на кулдаун переписан под новое поведение.
- **Ограничение:** Warren за сутки −69%, Jellykit +2005% — витрина показывает оборот, а не свежесть входа, и текст сводки это оговаривает («повод проверить вручную»).
- **Что НЕ трогали:** остальные гейты витрин (возраст ≥30 мин, |Δ24ч| ≤1000% для новых пулов, сделки/трейдеры), дедуп и часовой кулдаун, token_watch и X-контур, контур доставки, торговлю, спеки FROZEN, systemd, .env.

## 03.12.2026 — сигналы разгона пересобраны по истории (запал / тихий набор / аномалия + KOL)

- **02:16 UTC** — прямое указание владельца: «внедряй все 4» по итогам разбора истории JOB (3 997 пятиминутных свечей, 11-22 → 03.12 02:05, 13,3 дня, 7 разгонов ≥+20%/час) и CLAUDIA (2 998 свечей, 10,4 дня, 3 разгона).
- **Что показала история:** прежнее правило «объём ≥10× медианы суток при почти плоской цене» на JOB сработало 6 раз за 13 дней, и **ни одно** срабатывание не дало +15% за 2 часа (медиана максимума +3,5%, медиана просадки −8,9%): оно ловило разгрузку ПОСЛЕ движения, потому что всплески JOB приходят вместе с ценой (+3…+11% за свечу). Запал — объём не ниже `max(3× медианы, 0,7× p95 суток)` и свеча ≥+2,5% — накрыл 7 из 7 разгонов; медиана хода к пику +8,9% за 2 ч, 29% сигналов дают ≥+15%, медиана просадки −6,4%.
- **Что сделано:**
  1. **`scripts/token_watch.py`** — вместо одного правила три сигнала по закрытым 5-мин свечам: **запал** (порог калибруется по самому токену, потому что единый ×3 не переносится: у CLAUDIA p95 ≈ 6× медианы и он даёт вдвое больше ложных), **тихий набор** (рост ≥8% за 30 мин при объёме 0,8–2,5× медианы — 02.12 у JOB шёл 35 минут ДО первого всплеска объёма), **аномалия объёма** (≥20× медианы при любом движении цены; прежнее требование плоской цены снято, направление сообщается текстом). Текст запала прямо говорит «смотреть, а не вход» и приводит цифры риска.  Кулдауны 45/180/240 мин, ≤3 сигнала за тик; после запала «тихий набор» гасится на 3 часа. Абсолютный пол объёма **$2 000** на сигнал (5 мин для запала и аномалии, 30 мин для тихого набора): живой прогон 02:00 UTC показал, что у мёртвого BURNIE (медиана $9 за 5 мин) прежнее правило присылало «всплеск» $94 — относительный порог без денежного пола такое пропускает.
  2. **`scripts/x_announce_watch.py`** — добавлены KOL-аккаунты @CookerFlips (139 тыс. подписчиков) и @BrotherMKT (24,5 тыс.) в режиме `match=symbol`: ловится любой пост с `$JOB`/`dogwifjob`, без требования слов-анонса. Основание: запал 01.12 19:50 — через 2 минуты после твита @BrotherMKT; вспышка 02.12 20:05–20:25 — вокруг поста @CookerFlips 20:23. Оба аккаунта разрешены, по 21 посту записаны как прочитанные.
- **Проверка:** 228 тестов зелёные (+11: запал/тихий набор/аномалия, приоритет в обработчике, кулдаун, KOL-режим); прогон реализованных функций по истории даёт запал 3,2/сутки у JOB (7/7 разгонов) и 2,1/сутки у CLAUDIA (3/3), тихий набор 1,7 и 0,2/сутки, аномалия 0,2 и 1,3/сутки; живой прогон 02:18 UTC сразу дал «🤫 ТИХИЙ НАБОР: JOB» (+8,9% за 30 минут при 2,0× медианы, цена $0,006918) — сигнал работает на живых данных, а не только на истории. X-контур: rc=0, тишина (первый проход только знакомится с аккаунтами).
- **Ограничение:** выводы получены на 2 токенах, 10 разгонах и 13 днях — это не доказанная статистика; правило может не переноситься на другие токены, поэтому порог считается по истории каждого токена, а не фиксируется.
- **Что НЕ трогали:** торговлю (выключена), analyzer_main/msf_http/cabal_detector/sink, контур доставки `433a2c592e05` и его гейты, burnie_price_watch/sentiment/accum, пороги скоринга, гейты антискама dex_trend_watch, спеки FROZEN, systemd, .env.

## 03.12.2026 — JOB (DogWifJob) взят в наблюдение

- **01:39 UTC** — прямое указание владельца: mint `9Pq7aLAbhDG2tTnS22cm6kuysZVcZpLFE368HWuypump` «бери в наблюдение, жаль ты не нашел его раньше».
- **Что это:** DogWifJob (dogwifjob.com, X @dogwifjob_sol, TG @dogwifjob), пул pumpswap `HAUVBmNthCFmG9SRXMvZ1GAXNpU955hkPdSAsC2cx4C8`, живёт с 27.10 (~870 ч). Капитализация $6,1 млн, ликвидность $288 тыс., объём 24ч $1,66 млн, 21 211 сделок и ~1 000 уникальных трейдеров за сутки. RugCheck 1/100 — права mint/freeze отозваны, топ-10 всего 9,02%, 8 631 холдер, LP залочен; токен есть на CoinGecko.
- **Почему поздно:** движение шло двумя дневными шагами — 01.12 +85% ($0,00182 → $0,00335) и 02.12 +84% ($0,00335 → $0,00618, максимум $0,00786, объём $1,7 млн). В сводке DEX-витрин JOB появился один раз — 03.12 01:31 UTC (уже +66% за сутки), то есть на втором шаге: в витрину GeckoTerminal он попал позже, а в выборе 3 слотов трендов проигрывал вечным гигантам по абсолютному объёму.
- **Что сделано:** JOB добавлен в `TOKENS` (цена/ликвидность/саплай/пары, `scripts/token_watch.py`) и в `VOLUME_WATCH` (ранний сигнал по объёму, 5-мин свечи); его X-аккаунт @dogwifjob_sol — в `ACCOUNTS` X-вотча (`scripts/x_announce_watch.py`, аккаунт разрешён, 20 постов записаны как прочитанные). В `scripts/dex_trend_watch.py` порядок трендов переведён с абсолютного объёма на суточное движение (`rank_rows`), чтобы разгон, как у JOB, не вытеснялся TRUMP/ZEC.
- **Проверка:** 217 тестов зелёные (+1 на ранжирование); живой прогон — «👀 ВЗЯТ ПОД НАБЛЮДЕНИЕ: JOB», цена $0,006141, капа $5,98 млн, ликвидность $288 тыс., права отозваны, саплай 974,1 млн; журнал: 2 токена, 3 объёмных вотча, 4 X-аккаунта.

## 03.12.2026 — антискам в DEX-витринах: EXEN показал дыру в отборе

- **00:56 UTC** — владелец на сводку DEX-витрин («это же скам самый настоящий»). Проверка подтвердила: EXEN (mint `A4b8KjmdesH7fTWVC4gN51akEcZQm2dx8JvGZNympump`, пул pumpswap `Ekk8EbBd…`) — пул создан 00:25:58 UTC, то есть **6 минут** на момент сводки; цена +587 657% (×5 877) за полчаса при **18 сделках** и ~11 трейдерах; «ликвидность $927 тыс.» наполовину — бумажная стоимость раздутого токена, SOL-сторона ≈6 542 SOL; RugCheck: single holder 20,42%, «high market cap per holder», score 12 042 (normalised 53). Классический памп на тонкой книге, а не находка.
- **Что исправлено** — `scripts/dex_trend_watch.py` (антискам для новых пулов): минимальный возраст пула **30 мин**, минимум **60 сделок** за сутки, минимум **30 уникальных трейдеров** (если биржа отдаёт поле), предел разгона **|Δ24ч| ≤ 1000%** (больше — вход уже поздний). В сводке: возраст в минутах для молодых пулов, число трейдеров, честная формулировка без утверждения «реальные деньги» и прямая оговорка, что скачок цены без сделок — разводка. Пороги по деньгам (ликвидность/объём) и логика трендов не тронуты.
- **Проверка:** 216 тестов зелёные (+6 новых, включая кейс с реальными атрибутами EXEN); живой прогон: EXEN `accept_new=False` по трём гейтам (18 сделок, 11 трейдеров, +587 657%); из 20 свежих пулов витрины сейчас проходят 0 (все возрастом 1 мин) — это ожидаемо, качество вместо шума; тренды — 9 из 20.

## 02.12.2026 — «делай все 4»: закрыт класс опоздавших алертов (CLAUDIA/BURNIE)

- **01:15 UTC** — прямое указание владельца в Telegram («делай все 4») по разбору: мы не поймали начало взрывного роста CLAUDIA 01.12 (+178,6% за час, ATH $0,023934 в 18:15) и ход BURNIE 22.11 (+24,8% за 16 ч) — сигналы приходили уже на откате. Корень: и цены, и пороги смотрели только на цену, а она самый поздний индикатор; опрос шёл реже, чем длится движение (CLAUDIA: рывок внутри одного 5-мин окна между тиками 18:08 и 18:23 при объёме ×21 уже в 18:05; BURNIE: 4-часовой тик + baseline, сдвигавшийся вместе с ценой → 50 запусков, 0 алертов).
- **Что сделано (4 контура):**
  1. **Ранний сигнал по объёму** — `scripts/token_watch.py`: 5-мин свечи GeckoTerminal по главному пулу, объём последней **закрытой** свечи ≥10× медианы суток при почти плоской цене (|Δ|≤10%) → алерт «объём растёт раньше цены»; наблюдение за CLAUDIA, BURNIE, GROKSIE; антиспам 60 мин на токен, не больше 2 сигналов за тик; тик крона 15 → 5 мин (`b4b6d759bcb1`). Проверено на живых данных: в 01:14 UTC CLAUDIA дала ×12 при цене +1,0%.
  2. **X-вотч анонсов** — новый `scripts/x_announce_watch.py` + крон `a096f1edfff6` (5 мин): читает посты аккаунтов наблюдаемых токенов (@SolClaudia_, @claudia_popstar, @GroksieOnMars, @BurnieSendersX) через веб-сессию `x_web` (без кредитов X API), сообщает только новые посты с признаками анонса (announcement/listing/partnership/airdrop/«big news»/Grok voice/tier-1 CEX), дедуп по id, свежесть ≤6 ч, кулдаун 20 мин на аккаунт, ≤3 сообщения за тик. На клаудии это дало бы +1 ч 15 мин форы (тизер 16:51 UTC).
  3. **Починка BURNIE price watch** — `burnie_price_watch.py` + крон `ba5712e3dfa2` (тик 4 ч → 15 мин): сравнение со **скользящими окнами** (цена 1 ч назад и 24 ч назад) вместо цены прошлого запуска, порог ±20% (решение Сергея 21.08) без изменений; первичная история подтягивается часовыми свечами, первый тик — только знакомство; доставка переведена на stdout крона (прямой Bot API с токеном из `rab9/.env` отдаёт 401 — алерт молча терялся бы); пауза 60/120 мин после разобранного события. **Отдельная находка:** профильная копия скрипта (`~/.hermes/profiles/rab9/scripts/burnie_price_watch.py`) была копией от 21.08 — тот же класс мины, что 07.11 у sentiment-трекера; заменена шимом на канон (старая сохранена как `.bak-stale-20260821`).
  4. **Расширение охвата** — новый `scripts/dex_trend_watch.py` + крон `57fa1667f754` (15 мин): витрины GeckoTerminal (тренды и новые пулы Solana) с жёсткими порогами (тренды: ликв ≥$150 тыс., объём 24ч ≥$1 млн, сделок ≥1500, возраст ≥2 ч; новые пулы: возраст ≤24 ч, ликв ≥$60 тыс., объём ≥$300 тыс.), дедуп 24 ч, резерв слотов под новые пулы, не чаще сообщения в час. Живой прогон отдал 5 записей (TRUMP, CLAUDIA, STONK, ZEC, JOB).
- **Проверка:** 210 тестов pytest зелёные (45 новых: 13 `test_burnie_price_watch.py`, 11 `test_x_announce_watch.py`, 12 `test_dex_trend_watch.py`, 9 в `test_token_watch.py`); живой прогон каждого контура; крон-джобы обновлены/созданы. Спецификация: spec_drift_log (строка 01:14), ops-runtime без scenario-карточек — WHITELIST `check_scenario_map.py` дополнен.
- **Что НЕ трогали:** торговлю, analyzer/msf_http/cabal_detector/sink, контур доставки `433a2c592e05` и его гейты, sentiment/accum-контуры BURNIE, пороги скоринга, спеки FROZEN, systemd.
- **23:25 UTC — GROKSIE снят с наблюдения** (прямое указание владельца: «groksie убери из наблюдения»): убран из `VOLUME_WATCH` (ранний сигнал по объёму) и из `ACCOUNTS` X-вотча анонсов, поправлены докстринги `token_watch`/`dex_trend_watch`, имена кронов `b4b6d759bcb1` и `a096f1edfff6` больше не содержат GROKSIE; ключи GROKSIE вычищены из журналов состояния (`data/token_watch_state.json`, `data/x_announce_state.json`; бэкапы `.bak-groksie-20261202`). CLAUDIA и BURNIE наблюдение продолжают. Проверка: 210 тестов зелёные, живой прогон обоих контуров через шимы — rc=0, тишина.

## 24.09.2026 — 60-й день без MSF-сигналов

- **23:1x** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **60-й день без сигналов** (27.07–24.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 3575936 active (с 11.09 06:06 UTC), MSF Listener PID 3575937 active (тот же рестарт 11.09 06:06), MSF HTTP :8089 → 200 (`ok=true`, «healthy»). Ошибки core за день — 0 (journal 24h). Листенер — 6 transient-записей (все штатные long-poll `read operation timed out`, 01:12–19:59). Live DexScreener (BURNIE, пара `5tYFviFW`, solana): price $0.001625, MC $1.58M, liq $268K, vol24 $120K, 24h **+3.93%** (лёгкий отскок после отката 14.09 −9.98%), txns buy/sell 501/570 (ratio 0.88 — смешанно). X API жив (oauth2 whoami отвечает, не 402). GMGN read-only, trading disabled. Код бота за день не менялся; в репо за день: AGENTS.md audit fixes D1-D5 + D3 residual (LLM backend canon: xAI напрямую + cron glm-5.3-flash, одобрено Сергеем; коммиты eaf24b0, 173c6c7, 794ce68, b1db3f7, b11ca6b). Наблюдение: в CHRONOLOGY нет датированных idle-записей за 15–23.09 (при chrono-коммитах в эти дни) — возможно, journal-тело писалось только частично; не критично, инфраструктура по логам стабильна весь период.

## 14.09.2026 — 50-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **50-й день без сигналов** (27.07–14.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 3575936 active (с 11.09 06:06 UTC), MSF Listener PID 3575937 active (тот же рестарт 11.09 06:06), MSF HTTP :8089 → 200 (`ok=true`, «healthy»). Ошибки core за день — 0 (journal grep по error/exception пуст). Листенер — 8 transient-записей (штатные long-poll timeouts). Live DexScreener (BURNIE, `CGEDT9QZ…Spump`): price $0.001336, MC $1.30M, liq $226K, vol24 $119K, 24h **−9.98%** (продолжение отката с боковика $0.00148 от 13.09), txns buy/sell 430/451 (ratio 0.95 — смешанно). X API: не проверялся отдельно в этой записи (вчера whoami отвечал, не 402). GMGN read-only, trading disabled. Код бота за день не менялся; в репо за день коммитов нет (последний c640b0f chrono 13.09). Рабочее дерево: M .ci/check_scenario_map.py, M CHRONOLOGY.md (staged — эта запись), M spec_drift_log.md, ?? briefings/2026-09-10.md, ?? briefings/2026-09-13.md (briefings — рабочие файлы крон-агента, код не менялся).

## 13.09.2026 — 49-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **49-й день без сигналов** (27.07–13.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 3575936 active (с 11.09 06:06 UTC), MSF Listener PID 3575937 active (тот же рестарт 11.09 06:06 — общий cause), MSF HTTP :8089 → 200 (`ok=true`, «healthy»). Ошибки core за день — только ночной `Telegram NetworkError Bad Gateway` 01:10 (кратко, ~5x handler error, transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — 8 transient-записей (штатные long-poll timeouts + 1x Connection reset 09:26). Live DexScreener (BURNIE, `CGEDT9QZ…Spump`, основная пара): price $0.001482, MC $1.44M, liq $234K, vol24 $91.9K, 24h **+4.42%** (пауза после отката, боковик у $0.00148), txns buy/sell 288/371 (ratio 0.78 — продажи доминируют; рост на продавливании — осторожно). X API жив (oauth2 whoami отвечает, не 402). GMGN read-only, trading disabled. Код бота за день не менялся; в репо за день коммитов нет (последний cb8c88b chrono 12.09). Рабочее дерево: M .ci/check_scenario_map.py, M CHRONOLOGY.md (staged — эта запись), MM spec_drift_log.md, ?? briefings/2026-09-10.md.

## 11.09.2026 — 47-й день без MSF-сигналов

- **23:20** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **47-й день без сигналов** (27.07–11.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core MainPID 3575936 active (перезапуск 06:06:09 UTC — штатный, старый PID 14391 корректно завершился, новые PID не дублируют getUpdates; по логам за 24ч — 1x Telegram NetworkError Bad Gateway 01:10 и transient TimedOut при shutdown старого процесса, после 06:06 ошибок 0). MSF Listener PID 3575937 active (тот же рестарт 06:06 — вероятно, общая причина: VPS maintenance/upgrade; рассинхрона нет). MSF HTTP :8089 → 200. Листенер — 9 штатных long-poll timeouts (transient). Live DexScreener (BURNIE, `CGEDT9QZ…Spump`): price $0.001481, MC $1.44M, liq $237K, vol24 $241K, 24h **−12.52%** (продолжение отката с $0.0017 от 10.09), txns buy/sell 1161/971 (ratio 1.20 — покупки доминируют, но цена падает — продажа в стакан крупным объёмом). X API жив. GMGN read-only, trading disabled. Код бота за день не менялся; в репо за день коммитов нет (последний a93fb4a chrono 10.09). Рабочее дерево: M CHRONOLOGY.md (staged — эта запись).

## 10.09.2026 — 46-й день без MSF-сигналов

- **23:16** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **46-й день без сигналов** (27.07–10.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (с 08.08), MSF Listener PID 2422530 active (с 22.08), MSF HTTP :8089 200 (`ok=true`, health «healthy»). Ошибки core за день — 2x `telegram.error.Conflict: terminated by other getUpdates request` (22:45:27, 22:46:49 UTC, transient; живых дублёров бота нет — только PID 14391, self-resolved). Листенер — 9 штатных long-poll `read operation timed out` (transient). Live DexScreener (BURNIE, `CGEDT9QZ…Spump`): price $0.001695, MC $1.64M, liq $249K, vol24 $113K, 24h **+7.6%**, txns buy/sell 379/549 (ratio 0.69 — продажи доминируют; рост на продавливании — осторожно). X API жив (oauth2 search отвечает, не 402). GMGN read-only, trading disabled. Код бота за день не менялся; последний коммит c634dc5 (SDG: SHA closure c9e1d26, chrono 09.09). Рабочее дерево: M CHRONOLOGY.md (staged — эта запись).

## 09.09.2026 — 45-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **45-й день без сигналов** (27.07–09.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200 (`ok=true`, health «healthy»). Ошибки core за день — 0 (journal 24h). Листенер — 10 transient-записей (штатные long-poll timeouts). Live DexScreener (BURNIE, mint `CGEDT9QZ…Spump`): price $0.001583, MC $1.54M, liq $243K, vol24 $211K, 24h **−11.41%** (откат после вчерашнего +8%), txns buy/sell 809/897 (ratio 0.90 — смешанно). Baseline price-watch $0.001567 (обновлён 02:10), аномалий нет. X API жив. GMGN read-only, trading disabled. Код бота за день не менялся; за день в репо: daily infra sync 09.09 (0943307), SHA-закрытие chrono-записи 09.09 по GWT (3ab5cee, b360c3f), GWT sys.path-бутстрап в test_structured_reflection (e0e84fc/a1dc65d). Рабочее дерево: M CHRONOLOGY.md (staged — эта запись).

## 08.09.2026 — 44-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **44-й день без сигналов** (27.07–08.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (1м+ uptime, с 08.08), MSF Listener PID 2422530 active (2w3d, с 22.08), MSF HTTP :8089 200 (`ok=true`). Ошибки core за день — 0. Листенер — 6x штатных long-poll `read operation timed out` (02:42–16:11 — transient). Live DexScreener (BURNIE, пара `5tYFviFW`): price $0.001787, MC $1.73M, liq $260K, vol24 $223K, 24h **+8.13%** (умеренный разогрев), txns buy/sell 1022/1202 (ratio 0.85 — смешанно). X API жив (oauth2 whoami отвечает, не 402). GMGN read-only, trading disabled. Код за день не менялся. Вчерашний chrono-коммит 5346618 + briefings/2026-09-07.md закоммичены в 5346618; незакоммиченного кода в дереве нет.

## 05.09.2026 — 40-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **40-й день без сигналов** (27.07–05.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (28d uptime, с 08.08), MSF Listener PID 2422530 active (14d, с 22.08), MSF HTTP :8089 200 (`ok=true`). Ошибки core за день — 0. Листенер — 2x штатных long-poll `read operation timed out` (01:12, 20:32 — transient). Live DexScreener (BURNIE, пара `5tYFviFW`): price $0.001649, MC $1.60M, liq $249K, vol24 $114K, 24h **+2.66%** (боковик после отката), txns недоступны в снимке. X API жив (oauth2 whoami 200, не 402). GMGN read-only, trading disabled. Код бота за день не менялся; рабочее дерево держит незакоммиченные правки AGENTS.md (-44/+71 конденсация), burnie_price_watch.py (+34), burnie_sentiment_tracker.py (+125/-71), chart_analysis.py (+19), radar_x.py (+11) — от совместного rollout 05.09. Ранее за день: завершён rollout CONTRACT INDEX GATE (PROJECT_MEMORY_GRAPH.md + Gate 0.5 в AGENTS.md, коммиты d727c27, 06a6bb3). Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py, ?? briefings/, ?? лог-дампы от 21.08.

## 05.09.2026 — CONTRACT INDEX GATE rollout

- **причина** — Spec Drift Gate: введён единый контрактный индекс сессии, но rollout 05.09 не был закрыт датированной записью в CHRONOLOGY.
- **что сделано** — создан `PROJECT_MEMORY_GRAPH.md` (8 доменов: session-contract, telegram-ingest, signal-analysis, safety-gates, llm-verification, delivery-alerts, burnie-monitoring, persistence-config); в `AGENTS.md` после CONTEXT GATE вставлен CONTRACT INDEX GATE 0.5.
- **верификация** — проверены Boot Rule, Global Invariants, Domain Map (8 доменов), Change Routing и Spec Drift Gate; маршрут чтения: граф + AGENTS Gates на старте, остальные доки точечно по графу.
- **файлы** — `PROJECT_MEMORY_GRAPH.md`, `AGENTS.md`, `CHRONOLOGY.md`.

## 04.09.2026 — 39-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **39-й день без сигналов** (27.07–04.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (27d uptime, с 08.08), MSF Listener PID 2422530 active (13d, с 22.08), MSF HTTP :8089 200 (`ok=true`). Ошибки core за день — 0. Листенер — 7x штатных poll-ошибок (6x long-poll `read operation timed out`, 1x `Connection reset by peer` 20:55, 1x `502 Bad Gateway` 01:10 — transient, стандартное окно обслуживания Telegram). Live DexScreener (BURNIE, пара `5tYFviFW`): price $0.001623, MC $1.57M, liq $245K, vol24 $129K, 24h **−7.06%** (частичный откат после вчерашнего +29%), txns buy/sell 650/686 (ratio 0.95 — смешанно). X API жив (oauth2 whoami 200, не 402). GMGN read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (не закоммичено), ?? briefings/, ?? лог-дампы от 21.08.

## 03.09.2026 — 38-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **38-й день без сигналов** (27.07–03.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (26d uptime, с 08.08), MSF Listener PID 2422530 active (12d, с 22.08), MSF HTTP :8089 200 (`ok=true`). Ошибки core за день — только ночной `Telegram NetworkError Bad Gateway` 01:10–01:10:56 (2x handler error + traceback, transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — 5x штатных poll-ошибок (long-poll timeouts/transient). Live DexScreener (BURNIE `CGEDT9QZ…Spump`): price $0.001724, MC $1.67M, liq $255K, vol24 $266.6K, 24h **+29.06%** (заметный разогрев после -1.36% вчера), txns buy/sell 980/1130 (ratio 0.87 — смешанно). X API жив (whoami 200, не 402). GMGN read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (не закоммичено), ?? briefings/, ?? лог-дампы от 21.08.

## 02.09.2026 — 37-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **37-й день без сигналов** (27.07–02.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (25d uptime, с 08.08), MSF Listener PID 2422530 active (11d, с 22.08), MSF HTTP :8089 200 (`ok=true`). Ошибки core за день — только ночной `Telegram NetworkError Bad Gateway` 01:10 (5x handler error + traceback, transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — 6x штатных poll-ошибок (5x `read operation timed out`, 1x `Connection reset by peer` 02:12 — transient). Live DexScreener (BURNIE `CGEDT9Q…Spump`): price $0.001333, MC $1.29M, liq $219K, vol24 $83.9K, 24h **−1.36%**, txns buy/sell 134/75 (ratio 1.79 — покупки доминируют). X API жив (whoami 200, не 402). GMGN read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (не закоммичено), ?? briefings/, ?? лог-дампы от 21.08.

## 01.09.2026 — 36-й день без MSF-сигналов

- **09:xx** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **36-й день без сигналов** (27.07–01.09). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (24d uptime, с 08.08), MSF Listener PID 2422530 active (10d, с 22.08), MSF HTTP :8089 200 (`ok=true`). Ошибки core за день — только ночной `Telegram NetworkError Bad Gateway` 01:10–01:11 (2x handler error + traceback, transient, стандартное окно обслуживания Telegram, самовосстановился); прочие hits — traceback-строки того же инцидента. Листенер — 0 ошибок (grep посчитал только подсказки journal). Live DexScreener: price $0.001287, MC $1.25M, liq $215K, vol24 $158.7K, 24h **−20.18%**, txns buy/sell 671/887 (ratio 0.76 — продажи доминируют). X API жив (whoami 200, не 402). GMGN read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md, M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (не закоммичено), ?? briefings/, ?? лог-дампы от 21.08.

## 31.08.2026 — 35-й день без MSF-сигналов

- **05:51** — RAB9: idle day. 0 MSF-сигналов — **35-й день без сигналов** (27.07–31.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 active (23d uptime, с 08.08), MSF Listener PID 2422530 active (9d, с 22.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1). Ошибки core за день — только ночной `Telegram NetworkError Bad Gateway` 01:10 (traceback, transient, стандартное окно Telegram, самовосстановился). Листенер — 1x штатный long-poll timeout. Live DexScreener: price $0.001702, MC $1.65M, liq $250K, vol24 $73.9K, 24h **−1.56%**, txns buy/sell 271/246 (ratio 1.10 — смешанно). X API жив (whoami 200, не 402). GMGN read-only, trading disabled. Код за день не менялся. Обновлены: CHRONOLOGY.md (эта запись) + блок RAB9 в hermes-vault/10_System/Infrastructure Map.md (стадия, BURNIE-эталон 96/115, кроны, катализатор PolitiFi). Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (не закоммичено), ?? briefings/, ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt, ?? rab9.log.bak-20260821.

## 29.08.2026 — 33-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **33-й день без сигналов** (27.07–29.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (21d uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2422530 жив (7d uptime, с 22.08). Ошибки core за день — только ночной `Telegram NetworkError Bad Gateway` 01:10–01:11 (handler error + traceback, transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — штатный long-poll `read operation timed out` (6x за день). BURNIE price-watch жив, без аномалии цены. Live DexScreener: price $0.001993, MC $1.93M, liq $274K, vol24 $106K, 24h **−0.51%**, txns buy/sell 445/526 (ratio 0.85 — смешанно). X API жив (whoami 200, не 402). GMGN OpenAPI read-only, trading disabled. Код за день не менялся. Рабочее дерево без изменений: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (не закоммичено), ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt, ?? rab9.log.bak-20260821, ?? briefings/.

## 28.08.2026 — 32-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **32-й день без сигналов** (27.07–28.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (20d uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2422530 жив (6d uptime, с 22.08). Ошибки core за день — 0. Листенер — штатный long-poll `read operation timed out` (~7x) + 1x SSL handshake timeout 03:38 (transient). BURNIE price-watch жив, без аномалии цены. Live DexScreener: price $0.002003, MC $1.94M, liq $273K, vol24 $76.9K, 24h **−16.26%**, txns buy/sell 366/338 (ratio 1.08 — смешанно). X API жив (whoami 200, не 402). GMGN OpenAPI read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (не закоммичено), ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt, ?? rab9.log.bak-20260821, ?? briefings/.

## 26.08.2026 — отчёт BURNIE «залипал»: заголовок/вердикт не реагировали на цену

- **причина** — Сергей: «что вверх цена что вниз, отчет один и тот-же?». Разбор кода `format_alert` + `compute_weighted_score` показал 3 дефекта: (1) заголовок `🟢/🔴` считался ТОЛЬКО из сентимента X-постов, цена не участвовала; (2) вес «рынок» в скоре = 10/100, падение цены меняло вердикт на ±9 баллов — незаметно; (3) фаза `разгон` (markup) рисовалась даже при падении -15.8% (противоречие).
- **что сделано** — (A) заголовок теперь считает цену первым: `change_24h < -10%` → «🔴 цена падает (откат/слив)», `> +10%` → «🟢 цена растёт (разогрев)», иначе падает на сентимент. (B) вес «рынок» поднят 10→20 через перераспределение (сентимент 20→15, виральность 20→15), сумма весов = 100, пороги вердикта остались 75/55/35, отображение `({total}/100)`. (C) если `phase == markup` и цена падает >10% — фаза рисуется как «откат после разгона».
- **верификация** — `py_compile` OK; self-test двух сценариев на одном снимке: DOWN -15.8% → `market:2`, total 55, заголовок «🔴 цена падает», TA «фаза: откат после разгона»; UP +20% → `market:20`, total 73, заголовок «🟢 цена растёт». Вердикт реально двигается (Δ18 баллов), сумма весов = 100. Копия `~/.hermes/profiles/rab9/scripts/burnie_sentiment_tracker.py` синхронизирована (md5 совпадает). Cron берёт скрипт из `~/rab9/` (`cd ~/rab9 && python3 burnie_sentiment_tracker.py`), правка рабочая.
- **файлы** — `burnie_sentiment_tracker.py`.
- **откат** — `git checkout -- burnie_sentiment_tracker.py`.

## 25.08.2026 — 30-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **30-й день без сигналов** (27.07–25.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (17d uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2422530 жив (3d uptime, с 22.08). Ошибки core — 1x `Telegram handler error` httpx.ConnectError 15:20 (transient, самовосстановился). Листенер — штатный long-poll `read operation timed out` (~9x за день) + 3x SSL handshake timeout (07:58, 09:47, 13:08 — transient). BURNIE price-watch жив: baseline $0.002399, live $0.002426 — без аномалии, тишина. Live DexScreener: price $0.002426, MC $2.35M, liq $290K, vol24 $79.1K, 24h **−3.91%**, txns buy/sell 385/315 (ratio 1.22 — покупки слегка доминируют). dedupe: только BURNIE (96/115 HIGH CONVICTION, GMGN 10/15, verdict ⏳ WAIT | ❓ НЕИЗВЕСТНО). X API жив (whoami 200, не 402). GMGN OpenAPI read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (manipulation research от 21.08 — не закоммичено), ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt, ?? rab9.log.bak-20260821, ?? briefings/.

## 24.08.2026 — 29-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **29-й день без сигналов** (27.07–24.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (16d uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2422530 жив (2d uptime, с 22.08). Ошибки core — httpx.ReadError 09:08 (transient) + 2x `Telegram handler error` Bad Gateway 19:58 (transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — штатный long-poll `read operation timed out` (~20x за день) + 2x 502 Bad Gateway 01:13–01:39 (transient, стандартное окно обслуживания Telegram). BURNIE price-watch жив: baseline $0.002522, live $0.002497 — без аномалии, тишина. Live DexScreener: price $0.002497, MC $2.42M, liq $294K, vol24 $62.9K, 24h **+3.52%**, txns buy/sell 301/378 (ratio 0.80 — смешанно). dedupe: только BURNIE (96/115 HIGH CONVICTION, GMGN 10/15, verdict ⏳ WAIT | ❓ НЕИЗВЕСТНО). X API жив (whoami 200, не 402). GMGN OpenAPI read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (manipulation research от 21.08 — не закоммичено), ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt, ?? rab9.log.bak-20260821, ?? briefings/.

## 23.08.2026 — 28-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **28-й день без сигналов** (27.07–23.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (15d uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2422530 жив (с 22.08). Ошибки core — 0. Листенер — штатный long-poll `read operation timed out` (6x) + 2x SSL handshake timeout (00:35, 00:41) + 2x 502 Bad Gateway 01:11 (transient, стандартное окно обслуживания Telegram, самовосстановился). BURNIE price-watch жив: baseline $0.002415, live $0.002401 — без аномалии, тишина. Live DexScreener: price $0.002401, MC $2.33M, liq $285K, vol24 $276K, 24h **−13.18%**, txns buy/sell 1697/1417 (ratio 1.20 — покупки доминируют). dedupe: только BURNIE (96/115 HIGH CONVICTION, GMGN 10/15, verdict ⏳ WAIT | ❓ НЕИЗВЕСТНО). GMGN OpenAPI read-only, trading disabled. Код за день не менялся. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (manipulation research от 21.08 — не закоммичено), ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt, ?? rab9.log.bak-20260821, ?? briefings/.

## 22.08.2026 — 27-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **27-й день без сигналов** (27.07–22.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (14d uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2422530 жив (рестартован 08:09 после деплоя 409-фикса). Ошибки core — только ночной `Telegram NetworkError Bad Gateway` 01:10 (6x handler error + traceback, transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — 1x `Connection reset by peer` 14:11 (transient). BURNIE price-watch жив: baseline $0.002801 (обновлён 23:10), live $0.002769 — без аномалии, тишина. Live DexScreener: price $0.002769, MC $2.69M, vol24 $182K, 24h +7.38%, txns buy/sell 678/974 (ratio 0.70 — смешанно). dedupe: только BURNIE (96/115 HIGH CONVICTION, GMGN 10/15, verdict ⏳ WAIT | ❓ НЕИЗВЕСТНО). GMGN OpenAPI read-only, trading disabled. За день: 409-фикс msf_listener задеплоен (commit `3edd7d0`, listener рестартован), AGENTS.md конденсирован 307→284 + KPI (staged). Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged), M burnie_price_watch.py, M burnie_sentiment_tracker.py, M chart_analysis.py, M radar_x.py (manipulation research от 21.08 — не закоммичено), ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt, ?? rab9.log.bak-20260821, ?? briefings/.

## 22.08.2026 — лог-гигиена rab9.log + 409-защита msf_listener (по дампу 21.08)

- **причина** — Сергей выложил `LOG_DUMP_20260821_160833.txt` (593 строки): обе службы живы, но дамп выявил два дефекта гигиены. (1) `rab9.log` = 1850 байт, mod 30.06 — мёртвый файл с июньским traceback `OSError [Errno 98] Address already in use`, не пишется 2 мес (текущий процесс логирует только в journald через stdout). (2) 409-гонка `getUpdates` при рестарте (см. 19.08, 26.07) — защиты на уровне кода не было.
- **что сделано** — (A) `rab9.log` → `rab9.log.bak-20260821` (архив трупа, не удалял). (B) `msf_listener.py`: добавлен import `urllib.error` + в except-блок детект `HTTPError 409` → `log.warning` + `setWebhook` (drop_pending_updates) + sleep 5 с; прочие HTTP-ошибки → `log.error` + sleep 10. Логика сигналов не тронута.
- **верификация** — `py_compile msf_listener.py` OK; `operators.tests.test_operators` 30/30 OK (enforced-слой не задет); dry-детект `HTTPError(409).code == 409` → True. Живых дублёров листенера ровно один (PID 2514283), user-юнит msf disabled (гонка systemd закрыта 19.08) — патч кода = подстраховка на будущий ручной рестарт.
- **файлы** — `msf_listener.py` (изменён), `rab9.log` → `rab9.log.bak-20260821`.
- **откат** — `git checkout -- msf_listener.py`; `mv rab9.log.bak-20260821 rab9.log`.

## 22.08.2026 — конденсация AGENTS.md (307→284) + KPI-блок (аудит MGT_maccha)

- **причина** — недельный аудит MGT_maccha (21.08) записал красную находку: `rab9/AGENTS.md` = 307 строк (>порог 300) и KPI=0 (отсутствуют метрики). Задача: сжать до <300 без потери правил + добавить KPI.
- **что сделано** — rab9 подготовил конденсацию, но его write заблокировал анти-self-modification шлюз (защищённый AGENTS.md требует живого approval человека). Сергей выбрал вариант 3: Hermes применил cross-profile patch.
  - Удалены 5 дублей: `### Data Flow (полный цикл)` (ASCII = дубль Потока сигналов), `### Сервисы (systemd)` (= дубль Компонентов), `## Быстрые команды` (= дубль Инфраструктуры RAB9), дубли self-test/раздельно-с-Алиханом в «Правилах Сергея».
  - Добавлен `## KPI (метрики проекта)` — 5 метрик (сигналы/день, точность верификатора ≥80%, false-positive <15%, аптайм листенера 100%, latency <5 мин).
- **верификация** — `wc -l` = 284 (было 307); `grep CRITICAL GATES` = 2, `grep ENFORCED-ЗАКОНЫ` = 1, операторы check_destination/verifier/mutation/safety на месте; KPI = 1 вхождение (дубль не создан).
- **статус** — файл стабилизирован, откат доступен (`git checkout -- AGENTS.md`).
- **файлы** — `AGENTS.md` (изменён Hermes через cross-profile patch; зона rab9, правка по императиву Сергея).

## 21.08.2026 — внедрение manipulation research в код (buy_ratio, breakout-interest, KOL-swarm)

- **причина** — прикладное применение инструкции Grok по манипуляциям (`grok_manipulation_research_result.md`) в живые модули: выводы §3/§4/§5/§7, проверенные на BURNIE, перенесены в код.
- **что сделано** —
  - `burnie_price_watch.py`: в price-алерт добавлен `buy_ratio` (buy/sell 24h из DexScreener `txns.h24`, бесплатно). ≥1.3 → «покупки доминируют» (подтверждение пробоя покупками), <0.5 → «продажи доминируют ⚠️» (dump), иначе «смешанно». §4.
  - `chart_analysis.py`: новый флаг `smart_money_breakout_interest` — цена выше пробойного уровня при объёме ×1.5–×2.0 → «интерес», но ещё НЕ кандидат (полный breakout остаётся ×2.0). Ниже ×1.5 = шум. §3/§7.
  - `radar_x.py`: `large_mention_count` (аккаунты ≥50k) + warning `⚠️ KOL-SWARM`: ≥2 крупных аккаунтов упомянули в одном снимке без #ad/disclosure → вероятный заказной разогрев (paid shill), НЕ органика. §5.
- **статус** — правки в рабочем дереве, НЕ закоммичены. RAB9 Core не рестартован (enrichment-модули — изменения подхватятся следующим прогоном анализа).
- **файлы** — `burnie_price_watch.py`, `chart_analysis.py`, `radar_x.py`.

## 21.08.2026 — 26-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **26-й день без сигналов** (27.07–21.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (13d 15h uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2514283 жив (с 19.08). Core-ошибки — только ночной `Telegram NetworkError Bad Gateway` 01:10 (5x handler error + traceback, transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — штатный long-poll `read operation timed out` (6x за день). BURNIE price-watch жив: baseline $0.00255, текущая $0.00258 — без аномалии, тишина. Live DexScreener: price $0.00258, MC $2.50M, vol24 $500K, 24h −0.84%. dedupe: только BURNIE (96/115 HIGH CONVICTION, GMGN 10/15, verdict ⏳ WAIT | ❓ НЕИЗВЕСТНО). GMGN OpenAPI read-only, trading disabled. Код: 3 модуля правлены (внедрение manipulation research) — не закоммичено. Рабочее дерево: M CHRONOLOGY.md, M burnie_price_watch.py, M chart_analysis.py, M radar_x.py, ?? LOG_DUMP_20260821_160833.txt, ?? grok_manipulation_research_20260821_150547.txt.

## 21.08.2026 — BURNIE price-watch: крон чаще при аномалии цены + московское время

- ** причина ** — Сергей: крон BURNIE срабатывает 2 раза в сутки; нужно, чтобы при аномалии цены срабатывал чаще. Доп. требование: время переводить на местное автоматически (сейчас московский пояс).
- ** решение Сергея ** — порог аномалии **±20%** за короткое окно (~10 мин); поведение: сначала короткий цена-алерт → полный отчёт только если аномалия подтвердилась (удержалась на следующем тике). Полный трекер переведён с Бишкека (UTC+6) на Москву (UTC+3).
- ** что сделано ** — новый `burnie_price_watch.py` (no_agent, stdlib-only): DexScreener-цена (бесплатно, без X-кредитов) каждые 10 мин; двухфазная логика: (1) |Δ|≥20% → цена-алерт + фиксация `anomaly_ref`; (2) на следующем тике удержалась → запуск полного `burnie_sentiment_tracker.py` + полный отчёт; откатилась → ложная тревога, тишина. State в `~/.hermes/profiles/rab9/scripts/burnie_price_state.json`. Крон `ba5712e3dfa2` (profile rab9, `*/10 * * * *`, deliver local — скрипт self-send). Полный трекер `59d37ee6a323` (default) сдвинут: `0 0,12 * * *` → `0 3,15 * * *` (06:00/18:00 МСК).
- ** верификация ** — self-test трёх сценариев (baseline→тишина / скачок→алерт / удержание→полный отчёт) зелёный; live DexScreener ok (price $0.002228, MC $2.16M); реальный запуск из cron-dir: exit 0, baseline записан, тишина.
- ** файлы ** — `burnie_price_watch.py` (новый, + копия в scripts/).

## 21.08.2026 — фикс бага «пробой не ловился» (chart_analysis breakout) + апгрейд BURNIE-отчёта

- ** причина ** — Grok прошёл по `chart_analysis.py` (строки 646–712) и нашёл: breakout-детектор не ловит пробой, два из четырёх статусов (`candidate`, `confirmed`) — мёртвый код. Корень: `_support_resistance` кладёт в `resistance` только свинг-хаи `price > current` (строка 128), поэтому `current > resistance` всегда False, `above[n-1]` всегда False. Параллельный баг — в трекере `detect_warmup` (строка 2136 `price > resistance`) с тем же эффектом.
- ** что сделано ** — в `chart_analysis.py`: пробойный уровень теперь берётся как ближайший свинг-хай по МОДУЛЮ расстояния (`_breakout_res_price = min(swings["highs"], key=abs(p-current))`) — верх коридора, НЕ ATH (manipulation research §3). Он может быть НИЖЕ текущей цены → `candidate`/`confirmed` ожили. В `burnie_sentiment_tracker.py`: `fetch_chart_ta` тянет `breakout_status`/`smart_money_breakout`/`breakout_volume_ratio`/`breakout_resistance`/`rel_vol_14d`; `detect_warmup` переписан с мёртвого `price > resistance` на реальный `breakout_status`; `format_alert` показывает пробой в строке TA.
- ** верификация ** — `py_compile` чисто. Live: BURNIE price 0.002229, `breakout_status=confirmed`, `smart_money_breakout=True`, `breakout_volume_ratio=4.96`, `phase=markup high`. `detect_warmup` выдаёт «пробой сопротивления ПОДТВЕРЖДЁН (уровень $0.002074), объём ×5.0». Dry-run всего трекера — та же картина.
- ** файлы ** — `chart_analysis.py`, `burnie_sentiment_tracker.py`.

## 21.08.2026 — Grok Build: инструкция по манипуляциям перезапущена и сохранена

- ** причина ** — Сергей обнаружил: вывод Grok Build по манипуляциям мемкоинами пропал. Сохранились только промпты (`grok_research_prompt.txt` 07:34, `birdeye_eval_prompt.txt` 08:03), а сама инструкция (накопление → пробой → памп → раздача, ложный vs настоящий пробой) — ни в файлах, ни в CHRONOLOGY, ни в логах делегирования. Похоже, первый прогон не довели до конца или не записали вывод.
- ** что сделано ** — Grok Build перезапущен заново с готовым промптом `grok_research_prompt.txt` (`grok -p "$(cat grok_research_prompt.txt)" --output-format plain`), вывод сразу писался в файл. Завершился с кодом 0, stderr пуст.
- ** результат ** — `grok_manipulation_research_result.md` (38 КБ, 424 строки после чистки): полная инструкция для мониторинга RAB9 — цикл манипуляции (4 фазы), паттерны pump.fun (sniper/bundling/wash/KOL/rug), ядро «настоящий vs ложный пробой» (4 фильтра), ончейн-метрики раннего сигнала, X-классификация, карта аномалий A1–A10/B1–B6, сводные пороги. Reasoning-артефакт Grok Build из первой строки удалён.
- ** файлы ** — `grok_manipulation_research_result.md` (новый), `grok_manipulation_research_stderr.log` (пустой).

## 21.08.2026 — инцидент «msf-listener systemd vs фон» закрыт

- ** причина ** — два systemd-юнита на `msf-listener`: system (`/etc/systemd/system/`, active+enabled) и user (`~/.config/systemd/user/`, был enabled+inactive). User-юнит при автозапуске поднял бы второй long-poll на `@msf_rab_bot` → race/409. Плюс мёртвый дубль-поллер `msf_poller.py` (читал токен из несуществующего `~/rab9/msf_token.txt`).
- ** что сделано ** — `systemctl --user disable msf-listener.service` → user-юнит `disabled` (symlink `wants/` убран, unit-файл не удалялся, без `stop`). System-юнит НЕ трогали. `msf_poller.py` выпилен из обеих копий: `~/.hermes/scripts/` (не git) и `~/hermes-agent-lab/infra/scripts/` (git-tracked — коммит `45741eb` «remove duplicate msf_poller.py»).
- ** верификация ** — листенер жив и НЕ «фон»: PID **2514283** (`Ss`, с 19.08), PPID=1, cgroup `/system.slice/msf-listener.service` = это процесс system-юнита (MainPID 2514283). Offset пишется в `~/.hermes/secrets/rab9/msf_offset.txt` = **892536633** (обновлён 08:50). Ровно один `msf_listener.py`. System-юнит `active`+`enabled` (reboot-устойчив), user-юнит `disabled`+`inactive`.
- ** итог ** — инцидент закрыт: канон = systemd system-юнит (PID 2514283), дубль user-юнит отключён, поллер выпилен.

## 20.08.2026 — 25-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **25-й день без сигналов** (27.07–20.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (1 week 5 days uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2514283 жив (с 19.08). Ошибки core — только ночной `Telegram NetworkError Bad Gateway` 01:11 (2x, transient, стандартное окно обслуживания Telegram, самовосстановился). Листенер — штатный long-poll `read operation timed out` (2x: 00:46, 05:18) + 1x `Connection reset by peer` 12:31 (transient). Secrets-миграция подтверждена: offset пишется в `~/.hermes/secrets/rab9/msf_offset.txt` (892536613, обновлён 23:17), корневой `msf_offset.txt` остановился на 19.08 07:35 (892536610). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15, verdict ⏳ WAIT | ❓ НЕИЗВЕСТНО). GMGN OpenAPI read-only, trading disabled. Код за день не менялся (только CHRONOLOGY).

## 19.08.2026 — 24-й день без MSF-сигналов + secrets-миграция listener активирована

- **07:36** — MSF Listener рестартован (PID 14392 → **2514283**). Перед этим 2x `HTTP Error 409: Conflict` на getUpdates (05:24, 05:27) — временный race, n8n не активен (нет процессов/docker). Offset сохранён (`892536603`), апдейты не потеряны. Рестарт активировал secrets-миграцию от 13.08: новый листенер пишет offset в `~/.hermes/secrets/rab9/msf_offset.txt` (обновлён 23:15), корневой `msf_offset.txt` остановился на 07:35. Техдолг «listener работает на старом пути» закрыт.
- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **24-й день без сигналов** (27.07–19.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (1 week 4 days uptime, с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 2514283 жив. Core — 0 ошибок (только health-check GET). Листенер — штатные long-poll `read operation timed out` + 2x 409 Conflict утром (до рестарта). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15, verdict ⏳ WAIT | ❓ НЕИЗВЕСТНО). GMGN OpenAPI read-only, trading disabled. Код за день не менялся (только CHRONOLOGY).

## 18.08.2026 — 23-й день без MSF-сигналов (CHRONOLOGY agent не запускался)

- Пропуск: дневной CHRONOLOGY agent не отработал — записи за 18.08 в хронологии нет (заполнено задним числом по логам). Listener: штатные long-poll `read operation timed out` + 2x `502 Bad Gateway` 19:54 (transient, стандартное окно обслуживания Telegram). Core: 5 строк лога, 0 ошибок, 0 сигналов. 0 MSF-сигналов — **23-й день без сигналов** (27.07–18.08).

## 17.08.2026 — 22-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **22-й день без сигналов** (27.07–17.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (uptime с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 14392 жив. Ошибки — только ночной Telegram Bad Gateway 01:10 (5х `Telegram handler error` + traceback, transient, стандартное окно обслуживания Telegram, самовосстановился). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15). GMGN OpenAPI read-only, trading disabled. Код за день не менялся. Рабочее дерево: M CHRONOLOGY.md, M msf_listener.py (secrets-миграция с 13.08, listener НЕ рестартован — работает на старом пути), ?? kpi_report.py, ?? .kpi-proposal/, ?? briefings/.

## 16.08.2026 — 21-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **21-й день без сигналов** (27.07–16.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (1 неделя 1 день uptime, active с 08.08), MSF HTTP :8089 200 (`ok=true`, 127.0.0.1), MSF Listener PID 14392 жив. Ошибки — только штатный long-poll timeout листенера (7x за день: `read operation timed out`) + 1x ночной 502 Bad Gateway 01:11 (transient, стандартное окно обслуживания Telegram). Core — 0 ошибок (кроме пары NetworkError Bad Gateway 01:11, transient). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15). GMGN OpenAPI read-only, trading disabled. Код за день не менялся. GitHub: 0 коммитов за день. Рабочее дерево: M CHRONOLOGY.md (staged), M msf_listener.py (secrets-миграция с 13.08, listener НЕ рестартован — работает на старом пути), ?? kpi_report.py, ?? .kpi-proposal/, ?? briefings/.

## 15.08.2026 — Enforced-слой: финальный точечный проход safety/verifier/dedupe

- Причина: финальный Maker-проход по 4 дефектам enforced-слоя: `phase=dead` давал hard `DROP`, warning `INCONCLUSIVE` попадал в verifier context, ручные handlers не помечали `INCONCLUSIVE`, а dedupe-recap мог обходить safety-drop при повторе.
- Что исправлено:
  - `operators/operator_safety.py`: hard `DROP` оставлен только для `honeypot in {fail,true,1}` и `rugcheck=rugged`; `phase=dead` теперь `INCONCLUSIVE`, включая `honeypot=pass` + `rugcheck=low/medium`.
  - `msf_http.py`: `SAFETY_INCONCLUSIVE_WARNING` больше не добавляется до verifier; verifier получает чистый `full_report`, warning добавляется после возможного `fixed_text` replace и перед отправкой.
  - `handlers.py`: `/testsignal`, `RAB9_SIGNAL` и сырой Solana-адрес добавляют warning при `INCONCLUSIVE` после `DROP`-проверки.
  - `msf_analysis.py` + `msf_dedupe.py`: dedupe-запись сохраняет `safety_flags`, а `check_dedupe` считает запись junk, если эти флаги сейчас дают `DROP`; повтор `honeypot/rugged` не возвращает recap мимо safety.
- Проверка: `venv/bin/python -m unittest operators.tests.test_operators -v` → 30/30 OK; `venv/bin/python -m py_compile operators/operator_safety.py operators/tests/test_operators.py msf_http.py handlers.py msf_analysis.py msf_dedupe.py` → чисто; прямые вызовы `check_safety("pass","low","DEAD")` → `INCONCLUSIVE`, `check_safety("fail","","BUY")` → `DROP`.

## 15.08.2026 — Enforced-слой: третий проход Maker закрыл N1-N7

- Причина: независимый Checker второго прохода подтвердил прошлые 8 фиксов, но нашёл новые дефекты N1-N7: `rugcheck=high` дропал свежие мемкоины, `unknown` safety fail-open уходил как ALLOW, safety-факты собирались вторым API-прогоном, ручные входы обходили safety, а `FLAG` с `fixed_text` без маркера `📝` мог отправить сырой текст.
- Что исправлено:
  - `operators/operator_safety.py`: `DROP` только для `honeypot in {fail,true,1}`, `rugcheck=rugged`, `phase=dead`; `ALLOW` только при `honeypot=pass` и `rugcheck in {low,medium}`; всё остальное (`unknown`, `high`, пустые/непонятные значения) → `INCONCLUSIVE`.
  - `msf_analysis.py`: `build_compact_analysis_text(address, mode)` теперь возвращает `(text, safety_flags)`; `safety_flags` берутся из того же прогона (`onchain_data`, `rugcheck_report/rugcheck_level`, `phase_signal`); удалён дубль `collect_safety_flags`.
  - `msf_http.py`: убран второй safety-прогон; `INCONCLUSIVE` добавляет предупреждение в текст перед отправкой, `DROP` возвращает `dropped_safety`; `FLAG` с пустым `fixed_text` или без маркера `📝` → `hold_flag`.
  - `handlers.py`: `/testsignal`, `RAB9_SIGNAL` и сырой Solana-адрес распаковывают `(text, safety_flags)` и применяют safety-gate; при `DROP` отправляют короткое «⛔ сигнал отклонён safety-гейтом».
  - `operators/tests/test_operators.py`: добавлены регрессии для `unknown/high/rugged/pass+low/pass+medium`, int destination и blank `fixed_text`.
- Проверка: `venv/bin/python -m unittest operators.tests.test_operators -v` → 31/31 OK; `venv/bin/python -m py_compile $(rg --files -g '*.py' -g '!venv/**' -g '!_archive/**' -g '!magpie/**' -g '!loop_stops.py' -g '!structured_reflection.py')` → чисто; `rg -n "collect_safety_flags" *.py` → пусто; `rg -n "from telegram|from config|import dotenv" operators/` → пусто.

## 15.08.2026 — Enforced-слой: закрыт второй проход Checker по 8 дефектам

- Причина: независимый Checker нашёл fail-open и неполную интеграцию operator-layer после первого прохода.
- Что исправлено:
  - `operator_verdict_gate.py`: `FLAG` без `fixed_text` теперь `HOLD`, `FLAG` с непустым `fixed_text` → `ALLOW`.
  - `operator_safety.py`: входы нормализуются через `str(...).strip().lower()`, `honeypot=True/"true"/"1"/"fail"` → `DROP`, `phase=dead` case-insensitive.
  - `operator_config_guard.py`: пустой/None action → `BLOCK`, blank approval-token на mutating action → `HOLD`.
  - `loop_verifier.py`: отсутствующий/пустой `verdict` в JSON verifier → `REJECT` с note `Verifier verdict missing`.
  - `msf_http.py`: `send_msf_pairresolve` возвращает реальные статусы (`sent`, `blocked_destination`, `suppressed_verifier`, `hold_flag`, `dropped_safety`), HTTP `ok=true` только для `sent`; добавлен вызов `check_safety` после сборки анализа и до отправки.
  - `msf_analysis.py`: добавлен `collect_safety_flags(address)` без изменения сигнатуры `build_compact_analysis_text`; факты берутся из `onchain_check`, `rugcheck_client`, `chart_analysis`/`meme_score`/`phase_detector`, недоступные значения остаются пустыми.
  - `handlers.py`, `alerts.py`, `burnie_sentiment_tracker.py`: добавлен второй слой `check_destination` на обходных Telegram-отправках.
- Mutation-gate: реальных Python-точек `systemd_edit/env_edit/config_edit/deploy/restart_service` в живом RAB9 runtime не найдено; фиктивные хуки не добавлялись. Мутирующий shell `scripts/deploy.sh` не трогался по запрету на systemd/deploy.
- Проверка: `venv/bin/python -m unittest operators.tests.test_operators -v` → 25/25 OK; `find . -path './venv' -prune -o -name '*.py' -print0 | xargs -0 venv/bin/python -B -m py_compile` → чисто; `grep -rn "from telegram\|from config\|import dotenv" operators/` → пусто.

## 15.08.2026 — Детерминирование профиля: enforced-оператор-слой `operators/`

- Запуск по цепочке Operator Layer (Hermes GPT): Hermes оркестрировал, Grok строил read-only карту, Codex = Maker писал код, Hermes+Grok = Checker.
- Мандат Сергея: **автопилот** — сигналы шлются без approval-токена на каждое событие (24/7 монитор мемов); approval нужен **только на смену конфига / деплой**. DESTINATION_LOCK allowlist = **оба** чата: Cryptanalyst `-1004425561477` + Песочница `-1003979753733`.
- Создан enforced-слой `operators/` (7 файлов, 232 строки, stdlib-only, enum `Verdict`+`CheckResult`, fail-closed, `__all__`, без side-effects при import):
  - `verdict.py` — `Verdict(ALLOW/BLOCK/HOLD/DROP/REJECT/INCONCLUSIVE)` + `CheckResult`.
  - `operator_destination.py` — `DESTINATION_LOCK` (allowlist 2 чата).
  - `operator_safety.py` — `SAFETY_GATES` (honeypot=fail / rugcheck high|rugged / phase=DEAD → DROP).
  - `operator_verdict_gate.py` — `REJECT_DEFAULT` (fail-closed verifier).
  - `operator_config_guard.py` — `APPROVAL_REQUIRED` на mutating (systemd_edit/env_edit/config_edit/deploy/restart_service).
  - `tests/test_operators.py` — 18 юнит-тестов, все зелёные (`venv/bin/python -m unittest`).
- Интеграция в боевой код (точечно):
  - `msf_http.py`: ранний `DESTINATION_LOCK` в начале `send_msf_pairresolve` + verifier-gate fail-closed (`except → suppress`, было `passing through`); default verdict `PASS` → `REJECT`.
  - `loop_verifier.py`: fail-open `PASS` → `REJECT` в 3 ветках (no api_key / API error / format error / exception). Закрыта главная дыра «нет ключа → публикуем без проверки».
  - `handlers.py`: `send_long_to_chat` получил destination-check.
- **Техдолг (решено Сергей, вариант B):** оператор `operator_safety` написан и протестирован, но **НЕ вшит** в `send_msf_pairresolve` — вердикт «AVOID» при rugcheck/honeypot/DEAD пока формируется текстом внутри `msf_analysis`, структуры `safety` наружу нет. Подключить при рефакторинге `msf_analysis.build_compact_analysis_text` (1108 строк, сердце анализа, меняется в T-132/T-134) — не ломать живой контур.
- Проверка Checker (Hermes+Grok adversarial): 18/18 тестов, py_compile чисто, запрещённых импортов нет, `import operators` без side-effects.

## 15.08.2026 (2-я половина) — Детерминирование rab9: проход 2 + 3 (закрытие багов Checker)

- **Checker проход 1** (Grok adversarial) нашёл 8 багов: FLAG→ALLOW (fail-open), loop_verifier missing verdict → FLAG, HTTP 200 «sent» после заглушки, `check_safety` не вызван, `check_mutation` мёртв, destination-lock на 1 пути из 5, case/bool fail-open в safety+mutation.
- **Проход 2 Maker** закрыл все 8: FLAG с `fixed_text`→ALLOW / без→HOLD; missing verdict→REJECT; status-возврат `msf_http` (`ok=status=="sent"`); `collect_safety_flags` + `check_safety` в поток; destination-lock во все 5 путей (helper `destination_allowed`); нормализация case/bool. Итог: 25 тестов.
- **Checker проход 2** подтвердил 8/8 закрыто, но нашёл 7 новых (N1-N7). Критичный **N1**: `rugcheck_client` ставит `level="high"` при ЛЮБОМ mint/freeze authority (норма для свежих мемов), а `check_safety` дропал `high` → автопилот переставал слать сигналы. **N4**: `unknown` honeypot/rugcheck → ALLOW (fail-open).
- **Решение Сергея (15.08):** N1 — `rugged` (подтверждённый) → DROP, `high` → предупреждение в тексте, НЕ DROP; N4 — `unknown` → INCONCLUSIVE + пометка «⚠️ safety не подтверждена» в тексте; N2+N3 — единый прогон (`build_compact_analysis_text` возвращает `(text, safety_flags)`, убрать дубль `collect_safety_flags`); N5 — NO_BYPASS (safety на `/testsignal` + сырой адрес); N6 — FLAG+fixed без маркера → HOLD; N7 — тесты.
- **Проход 3 Maker** закрыл N1-N7: N1 `rugged`→DROP/`high`→INCONCLUSIVE; N4 `unknown`→INCONCLUSIVE+пометка; N2+N3 `build_compact_analysis_text`→`(text, safety_flags)` из того же прогона (убран `collect_safety_flags`); N5 safety-gate в `run_testsignal_analysis`+`plain_text_handler`; N6 FLAG+fixed без `📝`→HOLD; N7 тесты (31). Checker подтвердил N1-N7, нашёл остаточные: DEAD как hard DROP (ложный DROP на тихих micro-cap), warning до verifier, handlers INCONCLUSIVE без пометки, dedupe-обход DROP.
- **Проход 4 Maker (финал)** закрыл остаточные: (1) `phase=DEAD` → INCONCLUSIVE (не DROP) — hard DROP остались только `honeypot=fail`+`rugcheck=rugged`; (2) предупреждение INCONCLUSIVE вшивается ПОСЛЕ verifier (не ломает FLAG/FAIL); (3) handlers 3 ручных анализа помечают INCONCLUSIVE; (4) `msf_dedupe` пишет `safety_flags`, `_is_junk` режет recap при DROP. Итог: 30 тестов.
- **Финальный Checker (4-й):** 4 правки CLOSED, 8 регрессий чистые, DROP-регрессии нет. Детерминированный DROP = ровно 2 scam-факта. Автопилот НЕ молчит на `dead`/`high`/`unknown`. **Детерминирование завершено.**

## 20.07.2026 — Доставка отчётов: Песочница → Cryptanalyst

- Решение Сергея: боевой группы нет; Песочница (`-1003979753733`) — тестовая прослойка, не боевой контур. Команда: «применяй».
- `.env`: `TELEGRAM_GROUP_ID` → **`-1004425561477`** (группа Cryptanalyst).
- `rab9-crypto-hermes` перезапущен: PID **3164401**, `:8089` 200.
- При рестарте `msf_listener.py` упал — поднят вручную, PID **3164468**.
- Сергей: оба бота (`@msf_rab_bot`, `@rab2610bot`) добавлены в Cryptanalyst.
- Конвейер после переноса: Мемы → `@msf_rab_bot` → `msf_listener` → `:8089` → `rab9_bot` → **Cryptanalyst**.

## 26.07.2026 — MSF Listener мёртв с ~21.07 + перевод в systemd

- Сигнал в Мемах не подхвачен. Диагноз: `msf_listener.py` нет в процессах; входящих POST нет (только health); offset застрял на **21 июля**.
- Причина: ручной процесс не поднялся после ребута (с ~21.07). Всё между 21 и 26 июля — потеряно.
- Поднят вручную (PID 1164800), затем заведён **`msf-listener.service`**: `Restart=always` (10 с), `enabled`, ждёт `rab9-crypto-hermes`. В строю systemd-PID **1166144**. Старый ручной процесс убит штатно (SIGTERM 143).
- Первый прогон после починки: `6rgcqxm…frzs` — VERIFIER PASS 100 → ⚫ SKIP (liq **$11 315 < $20 000**, MC $24 344, Vol 24h $52 246). Лог: сигнал пришёл из **Cryptanalyst**, не догнался из Мемов.
- Урок (закрывает «Не сделано» от 07.07): listener без systemd не переживает ребут.

## 26.07.2026 — X API 402 credits depleted → пополнение

- Gap после инфры: BURNIE/`xurl` → **402**, `credits depleted`. Это не бот.
- Не путать биллинги: SuperGrok / opencodex `:10100` ≠ X API (`xurl` / OAuth1).
- Сергей пополнил. Проверка: `xurl search` 200, OAuth1 `radar_x` 200, BURNIE tracker **BULLISH**.
- Снимок: followers **18 991**, sentiment **pos**, bullish pos=21 / toly=7, recent 10: 427♥ / 238↻.

## 26.07–31.07.2026 — n8n ворует getUpdates @msf_rab_bot (две волны)

**Волна 1 (26.07):** тест-ссылка в Мемах. 409 Conflict на `getUpdates` — n8n workflow `MSF - Telegram AI Filter MVP` active, конкурирует с `msf_listener`. Workflow выключен, listener restart. Отработана 1 ссылка: `asvm3zu5hmmg…` → SKIP (liq **$7 121 < $20k**). Вторая ссылка — `dexscreener.com/robinhood/…` (**CIAO** / `c1a0`): listener игнорирует — только `dexscreener.com/solana/<addr>` или raw Solana base58.

**Волна 2 (~29–31.07):** снова пропуски; 2 суток **0 сигналов**, 409 нет — хуже: апдейты съедаются без конфликта. Root cause: Docker **`n8n-msf`** (PID 2251, порт **5688**) + `node …/n8n` — ~2 недели, **ни одного сигнала в RAB9 с 29 июля**. `docker stop n8n-msf`, `RestartPolicy: no`, `systemctl restart msf-listener`.

- Урок: 409 = видимый конфликт; тихий steal = 100% потеря без ошибки в логах RAB9.

## 28.07–02.08.2026 — BURNIE tracker: кредиты, один крон, vote-spam

- Аудит X: трекер **5 вызовов / 4 ч = 30/день**. Оптимизация: убраны пустой `search sentiment` и дубль `from:ACCOUNT` → **3 вызова / 12 ч = 6/день (−80%)**.
- Дубли кронов: `cbc130e06a9f` (профиль rab9) + `59d37ee6a323` + мёртвый weekly `9399c1b08b31` (default). Сведено в **один**: `59d37ee6a323` (default), **06:00 / 18:00 UTC** → Cryptanalyst. `monitor_burnie.py` мёртв (Birdeye off).
- DexScreener через urllib без User-Agent → **403**; с UA: MC $1.44M, price $0.001489, 24h −2.04%, vol $56K, liq $192K.
- Отчёт врал из‑за **vote-spam** («New Listing Around the Corner»). Фильтр: pos **12–13 → 7**, vote_spam=3 отдельно. Moonshot-голосование: топчемся месяц (02.07: 185→150 … 06.07 минимум **56**).
- Решение Сергея: катализаторы — **ноябрьские выборы (PolitiFi)** + накопление на кошельках, не Moonshot.

## 28.07–02.08.2026 — BURNIE: TA/OHLCV, фаза decay, крупные аккаунты

- Фаза: накопление у дна. DexScreener: $0.001492, MC **$1.45M**, liq $193K, vol $52K. История: **$25M MC → $1.4M (−94% ATH)**.
- Ошибка порога: «пробой 10%» для мемкоина — не сигнал.
- OHLCV бесплатно: **GMGN `market kline` — 100 дней** (с 24.04) + GeckoTerminal ~45 свечей/запрос; локальный архив `data/ohlcv_archive/` — **90 свечей**. Окно 45 копить.
- Баг фазы: acc **0.12** / dist **0.38** (оба < 0.5) + fallback `trend=DOWNTREND` (−94% ATH) → «раздача». Факт: `flat_days: 43`, RSI **39.3** → **decay**, не distribution.
- Бесплатные поля в отчёт: buy/sell **0.9** (249b/274s); холдеры **10 174**, bundler'ы **3 (7.0%)**; RugCheck низкий.
- Драйвер ≠ «buy/pump»: мелкие @ClipsByDough (128) / @NickLor04939359 — шум; пропущен ретвит **@AlphaAgentcall** из‑за `-is:retweet`. Солидный аккаунт: достаточно двусмысленного «BURNIE» / RT/лайк офиц. @BurnieSendersX.
- Grok Build: оператор **`retweets_of:BurnieSendersX`**. Пойман **@DangerousThinkg (129 530)** — RT офиц. поста (13 мин, 10♥ / 6 RT / 505 просм.). Вердикт впервые **СЛЕДИТЬ (69/100)** с катализатором.
- Бюджет X: **3 → до 6** вызовов (timeline офиц. + `retweeted_by`). `liking_users`: OAuth2 **403**, OAuth1 пусто даже при 271 лайке. Замена: **`like_count` spike** + quotes; окно свежести **3ч → 12ч**. `quote_fresh`: @Benji_Yugi (6 336) + @elonmusk.
- Крон в LLM-режиме обходил `[SILENT]`: агент читал JSONL и сам сочинял отчёт. Переведён на **script-first / no_agent**.

## 03.08.2026 — Отчёты BURNIE: тишина event-first + слоты Бишкек

- За день 0 отчётов. Крон в 06:00 UTC отработал, stdout **silent**. Снимки: **fol/pos/neg = 0** (вчера 18:03: fol **19 082**, pos 21). X API жив (`followers_count: 19 091`); пустой снимок + event-first → `[SILENT]`.
- Сергей: отчёт **всегда** в 06:00 и 18:00 по местному; катализаторы — со ссылками.
- Местное = **Бишкек UTC+6** → cron `0 6,18` UTC заменён на **`0 0,12 * * *`** (06:00/18:00 Бишкек). Event-first остался только внутри текста (подсветка драйвера).

## 2026-07-28 — T-182 GMGN OpenAPI cutover (read-only)

## 2026-08-09
- AGENTS.md: добавлена секция «Архитектура и инфраструктура» (сервер, сервисы, БД, API, data flow)

- **13:15** — `gmgn_client.py` переписан с scrape `gmgn.ai/defi/quotation` → **official `gmgn-cli` OpenAPI**.
- Enrichment: `token info` + `security` + `holders` → score 0–15 + security/tags для Grok.
- `msf_analysis.py`: `enrich_token()`, Grok block `GMGN OPENAPI (read-only)`, source tag `gmgn-openapi`.
- Trading **disabled** (API key Enable Trading=OFF). Swap не вызывается.
- Self-test BURNIE: score **10/15 strong**, holders=10251, top10=18.1%, renounced mint/freeze, locked.
- `gmgn-cli` path: `/home/hermes-workspace/.hermes/node/bin/gmgn-cli`, conf `~/.config/gmgn/.env`.
- RAB9 restarted: `rab9-crypto-hermes` active, `:8089/health` 200.

## 2026-07-28 — T-182 layer2: track SM/KOL + wallet-score

- **13:30** — `track_token_flow()` + `wallet_stats_score()` / `score_wallets()` in `gmgn_client.py`.
- `wallet_intel.cross_reference_makers(..., gmgn_wallet_scores=)` — SUPPLEMENT only, cabal P≥80% intact.
- `msf_analysis`: GMGN TRACK + WALLET-SCORE in Grok; source tags `gmgn-track`, `gmgn-wallet`.
- Self-test: SM wallet score 97/100 HIGH; track on live mint Smugs → distribution (26 SM hits).
- Trading still disabled. RAB9 restart OK, health 200.


## 2026-07-28 — Report quality fix (BURNIE path)

- Safe `.env` key parsers (meme_score/cabal/chart/onchain/creator/loop_verifier) — no crash on commented Birdeye.
- `meme_score.fetch_market`: mint fallback via DexScreener tokens endpoint.
- Summary report always shows: Score line + GMGN block + Track + wallet intel (no empty makers spam).
- Dedupe: junk Score 0 ignored; re-hit shows useful recap (name/MC/GMGN/verdict).
- Self-test BURNIE: Score **96/115 HIGH CONVICTION**, GMGN 10/15, clean structure; rehit recap OK.
- RAB9 restarted, health 200.


## 25.07.2026 — Profile memory created (Operator Watch)

- **15:50** — RAB9 profile memory created: `MEMORY.md` + `USER.md` в `~/.hermes/profiles/rab9/memories/`. Причина: Operator Watch обнаружил пустые memory-файлы профиля RAB9.
- No direct code changes today.

## 2026-07-24

- CONTEXT GATE (rule #0) added to `AGENTS.md`
- No direct code changes today

## 2026-07-20 — T-134 auto-sol study: 7 P0+P1 improvements

Имплементированы улучшения MSF-сигнального пайплайна по мотивам auto-sol (@0xrichboy, errnex/auto-sol).

### P0 (5 шт.)
1. **RugCheck gate** (`rugcheck_client.py`) — проверка rugcheck.xyz перед AI-анализом. Level=high/rugged → force AVOID.
2. **Score header** — детерминированная строка `Score X/115 TIER | liq=… vol=… risk=…` над AI-прозой. AI не может менять скор.
3. **Template fallback** (`msf_template.py`) — структурированная карта без LLM, когда Grok+DeepSeek недоступны.
4. **sourceTags** — provenance-строка в каждом сигнале (msf-telegram, dexscreener, rugcheck, gmgn, etc.)
5. **24h address dedupe** (`msf_dedupe.py`) — JSON `/data/msf_dedupe.json`. Повторный пинг → "already analyzed Xh ago".

### P1 (2 шт.)
6. **GMGN smart-money** (`gmgn_client.py`) — обогащение через GMGN rank endpoint. 403/empty → silent skip.
7. **Hard liq/MC pre-filter** — если liq < $20K или MC > $50M → skip. Настраивается через `MIN_LIQUIDITY_USD`, `MAX_MARKET_CAP_USD`.

### Изменённые файлы
- `meme_score.py` — новый pillar `score_whale()` (0-15 pts), GMGN+RugCheck входы, max=115, новые tier-пороги
- `msf_analysis.py` — интеграция всех 7 улучшений в `build_compact_analysis_text`
- `config.py` — новые env vars

### Новые файлы
- `rugcheck_client.py`
- `gmgn_client.py`
- `msf_dedupe.py`
- `msf_template.py`

## 2026-07-17 05:10 — Birdeye исключён из пайплайна

API key suspended. Код уже был устойчив — `safe_get` глотает ошибки, DexScreener подхватывает. Изменения:
- `.env`: ключ закомментирован
- `AGENTS.md`: Birdeye убран из описания пайплайна
- Все `get_birdeye_*()` возвращают пустые результаты при отсутствии ключа — пайплайн не падает

### Контекст
Hy3 free tier на OpenRouter истекает 20.07.2026 (через 5 дней). Простейший путь: переключить `RAB9_LLM=grok`.

### Изменения
1. **xAI API key** — восстановлен из hermes-vault (был отредактирован vault bootstrap). Policy обновлена: rab9-агенту добавлен доступ к xai.
2. **.env**: `RAB9_LLM=hy3 → grok`, `XAI_API_KEY` восстановлен.
3. **Service restart** — `systemctl restart rab9-crypto-hermes`, active, :8089 health 200.
4. **Тест-сигнал** — обработан (unsupported_chain на SOL-адрес — ожидаемо).

### Текущее состояние

| Компонент | Статус |
|-----------|--------|
| RAB9 Core | 🟢 active, Grok backend |
| MSF HTTP | 🟢 :8089, 200 |
| MSF Listener | 🟢 PID 10199 |
| LLM | 🟢 Grok (xAI API, $0.30/1M) |
| Hy3 | ⏳ работает до 20.07, fallback доступен |

### Стоимость
Hy3: $0 → Grok: $0.30/1M токенов. При текущем объёме сигналов — копейки.

## 2026-07-14 — Agent-Driven Development Rules

AGENTS.md: добавлены 8 правил делегирования в Codex CLI / Grok Build (build plan, security gate, verification ladder). Методика Tony Simons (wp-chatgpt-publisher). Skill: `codex-grok-delegation`.

## 2026-07-07 — Hy3 295B как основной LLM

### Контекст
Из закладок X: @NousResearch анонсировал Hy3 — бесплатный 295B MoE на Nous Portal. Проверен на OpenRouter (`tencent/hy3:free`). Показал лучший анализ чем Grok-3-mini: структурнее, конкретные цифры (Liq/MC%, Vol/MC%), 256K контекст.

### Изменения

**1. `token_intel.py` — добавлен `ask_hy3()`**
- OpenRouter API, free tier, 256K контекст
- `ask_llm()` — диспетчер: `RAB9_LLM=hy3|grok` из `.env`
- Hy3 по умолчанию, Grok как fallback

**2. Сравнение Hy3 vs Grok на $ANSEM**
- Hy3: структура с эмодзи, Liq/MC 1%, Vol/MC 4.3%, «обвал 30-50%», actionable-вердикт
- Grok: короче (200 vs 465 токенов), общие формулировки, менее конкретный
- Hy3 — $0 (free tier) vs Grok $0.30/1M

**3. RAB9 перезапущен с Hy3**
- `.env`: `RAB9_LLM=hy3`, `OPENROUTER_API_KEY=sk-or-...`
- Тест на $ANSEM: CABAL_EXPLOSION, VERIFIER PASS 100
- systemctl restart успешен

**4. AGENTS.md обновлён**
- LLM Backend: таблица Hy3 vs Grok
- Поток сигналов: Grok → Hy3

### Не сделано
- Hy3 free tier может закончиться (2 недели с 06.07). Нужен мониторинг.

### Контекст
n8n-вебхук перестал передавать сигналы из Мемов в RAB9. Порт 8089 снаружи доступен (200 OK), но POST-запросы от n8n не доходят. Пользователь потребовал исключить n8n и настроить прямую событийную модель.

### Изменения

**1. Удалён n8n из цепочки сигналов**
- Старая цепочка: Мемы → @msf_rab_bot → n8n → HTTP :8089 → RAB9
- Новая цепочка: Мемы → @msf_rab_bot → msf_listener.py → HTTP :8089 → RAB9

**2. Создан `msf_listener.py`** (`/home/hermes-workspace/rab9/msf_listener.py`)
- Событийная модель: long-poll Telegram API (getUpdates, timeout=30s)
- Триггеры: DexScreener-ссылка ИЛИ сырой Solana-адрес (44 символа base58)
- Форвард: POST на `localhost:8089/msf-signal` с заголовком `X-RAB9-SECRET`
- PID: 1770538 (background, нужно перевести в systemd)

**3. Обновлён `msf_poller.py`** (`/home/hermes-workspace/.hermes/scripts/msf_poller.py`)
- Секрет читается из `.env`, а не из `/proc/<pid>/environ`

**4. Обновлён `AGENTS.md`**
- Архитектура v2: два бота (@msf_rab_bot + @rab2610bot), полный поток сигналов
- Правила строительства v1: 8 правил (инфра-верификация, pre-deploy, cabal, wallet intel, откат, баги, self-test)
- Инфраструктурная верификация: добавлена проверка MSF Listener

**5. Канбан-доска crypto**
- Задача `t_b65deaac`: «Починить n8n-вебхук MSF: сигналы не доходят до RAB9 (:8089)»
- Статус: ready (n8n заменён на msf_listener.py, ожидает реальной проверки)

**6. Бекапы** (`/home/hermes-workspace/rab9/backups/0707_1747/`)
- AGENTS.md.bak, msf_listener.py.bak, msf_token.txt.bak, .env.bak

### Текущее состояние

| Компонент | Статус | PID |
|-----------|--------|-----|
| RAB9 Core (rab9_bot.py) | ✅ systemd | 1768139 |
| MSF HTTP (:8089) | ✅ 200 OK | внутри RAB9 |
| MSF Listener | ✅ background | 1770538 |
| Telegram (@rab2610bot) | ✅ polling | внутри RAB9 |
| Telegram (@msf_rab_bot) | ✅ слушает Мемы | внешний |
| Кабал-детектор | ✅ готов | — |
| Wallet Intel | ✅ 8 KABAL + 42 susp | — |

### Ожидание
Реальная проверка: когда кто-то кинет DexScreener-ссылку в Мемы → сигнал должен дойти до RAB9 и появиться в Песочнице.

### Не сделано
- MSF Listener не под systemd — при ребуте сервера упадёт
- BUGS.md не создан
- CHRONOLOGY.md создан задним числом (начиная с 07.07.2026)

---

## 2026-07-05 — Создание кабал-детектора

- `cabal_detector.py`: детекция PUMPFUN_WHALE_AIRDROP, KOL_ACTIVATION, CABAL_EXPLOSION, FLYWHEEL_ACTIVE
- `kol_wallets.json`: база кошельков KOL (Ansem + будет пополняться)
- Интеграция в MSF-пайплайн: перед каждым анализом → кабал-чек → алерт
- Паттерны $ANSEM сохранены в `data/cabal_pattern_ansem.md`

## 2026-07-22 — AutoHedge радиолокационная находка + проект idle

- **12:00** — X Hotspot Radar: обнаружен AutoHedge (@cyrilXBT) — open-source 4-agent Solana hedge fund (Director/Quant/Risk/Execution) + Orbit (KOL-tracking для ранних мемкоин-сигналов). → T-158: интеграция в RAB9 scoring/execution.
- **22-23.07** — Проект idle. MSF Listener жив, сигналов в канале нет. Git clean (Daily Audit 23.07). Hy3 free tier истекает — Grok как основной LLM.

## 2026-07-21 — Hy3 LLM миграция + Birdeye fallback

- **05:10** — Hy3 free tier на OpenRouter истекает 20.07.2026. xAI API key восстановлен из hermes-vault. RAB9_LLM переключён на grok как основной провайдер.

## 2026-06-20 — Миграция RAB9 на hermes-user

- Перенос с `/root/rab9/` → `/home/hermes-workspace/rab9/`
- Сервис `rab9-crypto-hermes.service`
- Три новых модуля: `trade_db.py`, `pair_trade_collector.py`, `pair_trade_analyzer.py`
- 190 226 сделок в базе, 22 токена
- Создан `wallet_intel.py`: кросс-референс 1354 кошельков
- Интеграция wallet intelligence в `msf_analysis.py`
- GitHub синхронизирован: `Gromykoss/rab9-crypto-bot`
- **25.07.2026 23:06** — chronology: auto-update 25.07.2026 (`ae899ce`)
- **26.07.2026 04:12** — chore: auto-sync 26.07 (`dcbfd16`)
- **26.07.2026 23:25** — CHRONOLOGY agent: idle day. 0 MSF-сигналов. Telegram NetworkError (Bad Gateway) в 01:10 — transient, самовосстановился. Health-чеки стабильны (:8089 200). MSF Listener PID 1166144 жив. Без изменений кода.
- **27.07.2026 04:07** — chore: auto-sync 27.07 (`9ed8b81`)
- **27.07.2026 04:08** — chore: auto-sync CHRONOLOGY 27.07 (`946aedf`)
- **27.07.2026 04:08** — chore: CHRONOLOGY final 27.07 (`0d2e5b1`)
- **27.07.2026 04:25** — smoke test (`de127c5`)
- **27.07.2026 23:30** — CHRONOLOGY agent: idle day. 1 токен (`6rgcQxmntX19GsUdcf79EQZVgkmDdBCiy4crPoCEFRZs`), 2 анализа (VERIFIER PASS 100 оба). Инфраструктура стабильна: RAB9 Core active (PID 3164401, 6d uptime), MSF HTTP :8089 200, MSF Listener PID 1166144 жив. 0 ошибок в логах.
- **28.07.2026 04:04** — chore: auto-sync 28.07 (`dd5b260`)
- **28.07.2026 23:30** — CHRONOLOGY agent: day summary. 3 токена, 8 анализов (включая 6x `CGEDT9Q...` BURNIE). 6 CABAL_EXPLOSION алертов. 2 ошибки `meme_score` list index out of range (09:49, 13:27 — self-healed). Telegram NetworkError 01:11 (10 ошибок, transient, самовосстановился). RAB9 перезапущен в 13:49 (PID 1983572). BURNIE: 96/115 СИЛЬНЫЙ, GMGN 10/15, 10257 держателей. Инфраструктура стабильна.
- **29.07.2026 04:07** — chore: auto-sync 29.07 (`f6ee381`)
- **29.07.2026 12:59** — MSF Listener перезапущен (новый PID 2365196). Причина: watchdog или ручной рестарт.
- **29.07.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов за весь день — только health-check'и :8089 каждые 15 мин. Инфраструктура стабильна: RAB9 Core active (PID 1983572, 1d+ uptime), MSF HTTP :8089 200, MSF Listener PID 2365196 жив. dedupe: только BURNIE (96/115). Контекст за день: удаление opencodex из всех профилей (включая rab9), перевод rab9 на DeepSeek. X API credits на нуле — BURNIE sentiment tracker не обновляется. GMGN OpenAPI read-only, trading disabled.
- **30.07.2026 04:04** — chore: auto-sync 30.07 (`2f4668a`)
- **30.07.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов за весь день — только health-check'и :8089 каждые 15 мин. Инфраструктура стабильна: RAB9 Core active (PID 1983572, 2d+ uptime), MSF HTTP :8089 200, MSF Listener PID 2365196 жив (1d+). Ошибки: 4x NetworkError Bad Gateway в 01:11 (transient, самовосстановился). dedupe: только BURNIE (96/115). X API credits на нуле с 27.07 — BURNIE sentiment tracker не обновляется. GMGN OpenAPI read-only, trading disabled. GitHub: 1 коммит за день (auto-sync).
- **31.07.2026 03:33** — security: add backups/ to .gitignore (`c926900`)
- **31.07.2026 04:04** — chore: auto-sync 31.07 (`5ebaba2`)
- **31.07.2026 11:20** — Circulation Graph добавлен в AGENTS.md: CAUSED/FIXED_BY/RESULTED_IN/LEARNED_FROM/APPLIED_TO edges. CIRCULATION_GRAPH.md скопирован из robot-man во все проекты включая RAB9.
- **31.07.2026 12:14** — Daily Audit: DeepSeek $8.10, 40 cron джоб 0 error, 0 MSF-сигналов за день. X API credits на нуле — BURNIE sentiment tracker не получает новые данные.
- **31.07.2026 18:02** — BURNIE sentiment tracker: pos, 19058 followers (-2), toly=3, голосование за листинг активно. Сентимент стабильно bullish, strong_negative=0.
- **31.07.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — только health-check'и :8089. MSF Listener перезапущен (новый PID 3432372, uptime 3 мин). Telegram NetworkError в 13:26 (httpx.ReadError — transient). RAB9 Core active (PID 1983572, 3d+ uptime). dedupe: только BURNIE (96/115). X API credits на нуле с 27.07. GMGN OpenAPI read-only, trading disabled.
- **01.08.2026 04:04** — chore: auto-sync 01.08 (`6bb8645`)
- **01.08.2026 10:00-23:59** — Шестой день без MSF-сигналов (27.07-01.08). Мемы молчат. Только health-check'и :8089 каждые ~15 мин. RAB9 Core active (PID 1983572, 4d+ uptime). MSF Listener PID 3432372 жив (20h+ uptime).
- **01.08.2026 01:10** — Telegram NetworkError (Bad Gateway). 4 ошибки за 5 секунд. Transient — самовосстановился. Паттерн повторяется каждую ночь в ~01:10 (Telegram maintenance window).
- **01.08.2026 18:02** — BURNIE sentiment tracker: 🟢 BULLISH. pos=20/neg=1. Фолловеры: 19,067 (±0). MC: $1.4M, Price: $0.001412 (+0.9%). Рынок flat — накопление. Вердикт: СЛЕДИТЬ (69/100). X API credits на нуле — search-слой заглушен, данные не обновляются.
- **01.08.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов. Инфраструктура стабильна: RAB9 Core 4d+, MSF HTTP :8089 200. 0 ошибок кроме ночного NetworkError. GitHub: 0 коммитов кроме auto-sync. X API credits на нуле с 27.07 — 6-й день. GMGN OpenAPI read-only, trading disabled. dedupe: только BURNIE.
- **02.08.2026 00:29** — chore: auto-sync 02.08 — burnie tracker, chart analysis, strategy (`337db8b`)
- **02.08.2026 04:21** — chore: auto-sync 02.08 (`5092e9d`)
- **02.08.2026 07:42** — fix: ban X write operations in Rab9 profile (caused rogue reply 01.08.2026) (`ee49ad6`)
- **02.08.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — 7-й день без сигналов (27.07-02.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core active (PID 1983572), MSF HTTP :8089 200, MSF Listener PID 3432372 (20h+ uptime). 0 ошибок в логах. BURNIE: 0 свежих X-взаимодействий (X API credits на нуле). dedupe: только BURNIE (96/115). GMGN OpenAPI read-only, trading disabled. GitHub: 1 коммит за день (ban X write ops).
- **03.08.2026 00:19** — chore: auto-sync 02.08 night — chart, gmgn, meme_score, msf, onchain, token_intel + honeypot_check + llm_fallback test (`c79ef34`)
- **03.08.2026 00:23** — fix: BURNIE tracker — не ронять прогон при rate-limit X API (user_data=None) + CHRONOLOGY sync (`0f024f3`)
- **03.08.2026 04:06** — chore: auto-sync 03.08 — chrono (`036bfaa`)
- **03.08.2026 12:37** — BURNIE tracker fix: добавлен `x_api_errors` флаг + `format_degraded()` — при сбое X API теперь приходит короткий отчёт «⚠️ трекер жив, X API недоступен» вместо молчания. Скрипт синхронизирован в `~/.hermes/profiles/rab9/scripts/`.
- **03.08.2026 15:44** — MoA Auto: `moa-auto` скилл в общем доступе. AGENTS.md RAB9 обновлён: «⛔ НИКОГДА `delegate_task` без `acp_command`». Codex через `acp_command='codex'`, Grok через `acp_command='grok'`.
- **03.08.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — 8-й день без сигналов (27.07-03.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core active (PID 1983572, 6d uptime), MSF HTTP :8089 200, MSF Listener PID 3432372 жив. 0 ошибок в логах. BURNIE: X API credits на нуле 8-й день — трекер даёт деградированный отчёт. dedupe: только BURNIE (96/115). GMGN OpenAPI read-only, trading disabled. GitHub: 0 коммитов за день.
- **04.08.2026 04:06** — chore: auto-sync 04.08 (`151bbac`)
- **04.08.2026 ~14:39** — RAB9 Core перезапущен (systemctl restart). Причина неясна — возможно, перезагрузка сервера. Новый PID 795. MSF Listener рестартован вместе с ним (новый PID 796, оба под systemd).
- **04.08.2026 01:10** — Telegram NetworkError (Bad Gateway). 8 ошибок за 5 секунд. Transient — самовосстановился. Стандартное окно обслуживания Telegram.
- **04.08.2026 12:11** — BURNIE sentiment tracker: 🟢 BULLISH. pos=23/neg=3. Фолловеры: 19,133 (+17). 5 катализаторов: jeremy_cheely (10.7K), RedGhostLover (7.7K), Tonybiskits (6.9K) + RT-спайки. X API credits восстановлены — трекер работает в полном режиме (не degraded).
- **04.08.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — 9-й день без сигналов (27.07-04.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core active (PID 795, 7h uptime), MSF HTTP :8089 200, MSF Listener PID 796 под systemd. 8 ошибок (только ночной NetworkError — transient). BURNIE: X API жив, трекер в полном режиме, сентимент стабильно bullish, 19,133 подписчиков. dedupe: только BURNIE (96/115). GMGN OpenAPI read-only, trading disabled. GitHub: 1 коммит (auto-sync). Рабочее дерево чистое.
- **05.08.2026 04:03** — chore: auto-sync 05.08 (`f3db1e2`)
- **05.08.2026 07:18** — RAB9 Core перезапущен: новый PID 802, MSF Listener PID 804 (под systemd). Health :8089 200. Причина перезапуска: перезагрузка VPS или systemctl restart.
- **05.08.2026 10:07** — Инфраструктурное: Kimi API ключ удалён из всех конфигов (включая RAB9). Vision уходит на DeepSeek. `context_file_max_chars` поднят 20K → 30K для всех 5 профилей (включая rab9). Memory clean: 96% → 51%.
- **05.08.2026 11:29** — Buzz-брифинг: BURNIE bullish, 19,133 подписчиков. 9-й день без MSF-сигналов. RAB9 в брифинге: «всё штатно».
- **05.08.2026 12:07** — Daily Audit: rab9 0 cron-джоб, git clean (только CHRONOLOGY + AGENTS.md staged). CHRONOLOGY свежесть 8h.
- **05.08.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — 10-й день без сигналов (27.07-05.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 802 (16h uptime), MSF HTTP :8089 200, MSF Listener PID 804. 0 ошибок в логах. BURNIE: X API жив, трекер в полном режиме. dedupe: только BURNIE (96/115). GMGN OpenAPI read-only, trading disabled.
- **06.08.2026 04:03** — chore: auto-sync 06.08 (`df5a517`)
- **06.08.2026 23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — 11-й день без сигналов (27.07-06.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 802 (1d 16h uptime), MSF HTTP :8089 200, MSF Listener PID 804 под systemd. 3 ошибки: ночной NetworkError (01:11, 2x) + Conflict (04:50, getUpdates race — transient). BURNIE: dedupe 96/115, X API жив (трекер в полном режиме). GMGN OpenAPI read-only, trading disabled. GitHub: 0 коммитов кроме auto-sync. Рабочее дерево чистое.

## 07.08.2026 — xAI key fix + agent-bus escalation rules

- **08:21** — Buzz agent-bus: всем профилям (включая RAB9) добавлена директива «ДОКЛАД HERMES В AGENT-BUS» в SOUL.md. Обнаружил проблему → напиши @Hermes в agent-bus.
- **10:19** — xAI API key восстановлен. radar_x тестовый скан BURNIE: ok=True, 10 постов. Инцидент #005 закрыт. X-радар RAB9 полностью функционален.
- **14:10** — RAB9 Core перезапущен: PID 802 → 3927992. Причина неясна (возможно, VPS reboot). MSF Listener перезапущен вместе с ним.
- **15:15** — Ещё один рестарт RAB9 Core: PID 3927992 → 78799. MSF Listener → PID 78800. Оба под systemd.
- **01:11** — Telegram NetworkError (Bad Gateway) — transient, стандартное окно обслуживания.
- **05:49** — Telegram NetworkError (httpx.ReadError) — transient, самовосстановился.
- **23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — 12-й день без сигналов (27.07-07.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 78799 (8h uptime), MSF HTTP :8089 200, MSF Listener PID 78800. 2 ошибки (оба NetworkError — transient). BURNIE: dedupe 96/115, X API жив. GMGN OpenAPI read-only, trading disabled. GitHub: 0 коммитов кроме auto-sync.

## 08.08.2026 — VPS hardening: localhost-only порты + платформенные изменения

- **07:45–07:48** — Харденинг VPS: все сервисы перезапущены, порты закрыты на localhost. RAB9 Core PID 14391, MSF Listener PID 14392 (offset 892536603 сохранён — апдейты не потеряны). `:8089/health` **200**, порт 8089 теперь слушает только `127.0.0.1`.
- Пост-харденинг проверка: **0 ошибок**/exception за 30 мин, исходящие живы (Telegram API 302, DexScreener 200). У RAB9 нет входящих публичных портов — localhost-связка listener→core не затронута.
- Замечено: на `127.0.0.1:8099` висит `python3` PID 1072 — **НЕ RAB9** (чужой процесс, не трогал).
- Платформенные изменения (Hermes infra, код RAB9 не менялся): новый memory-слой NexusOS, разделение очередей bridge, buzz-каналы в конфигах. RAB9-профиль работает штатно.
- **security:** `.env.bak*` добавлен в `.gitignore` — не коммитить бэкапы с секретами (обнаружен незакоммиченный `.env.bak.0808_0748`).
- **08.08.2026 12:38** — chore: CHRONOLOGY 08.08 — VPS hardening (localhost-only ports) + security: .env.bak* in .gitignore (`6f04a53`)
- **08.08.2026 12:40** — chore: CHRONOLOGY 08.08 — VPS hardening, NexusOS memory layer, bridge queues, buzz configs (`86d3dc8`)
- **08.08.2026 12:43** — chore: CHRONOLOGY 08.08 — record 86d3dc8 (auto-sync) (`3801c70`)
- **08.08.2026 12:43** — chore: CHRONOLOGY 08.08 — record 3801c70 (auto-sync) (`4715404`)

## 09.08.2026 — 13-й день без MSF-сигналов

- **04:06** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — 13-й день без сигналов (27.07-09.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 (поднят вместе с RAB9 после харденинга). 6 health-check'ов за смену, 0 ошибок. dedupe: только BURNIE (96/115). GMGN OpenAPI read-only, trading disabled. GitHub: 0 коммитов кроме авто-синков CHRONOLOGY. Платформенные изменения (buzz-каналы, NexusOS, bridge queues) не затронули RAB9.
- **09.08.2026 00:32** — chrono: 2026-08-09 (`1440bf7`)
- **09.08.2026 06:13** — docs: секция «Архитектура и инфраструктура» (Сервер, Сервисы, БД, API, Data Flow) (`091331b`)
- **09.08.2026 10:00** — AGENTS.md: добавлено правило #0 «ЯЗЫК» — все reasoning/ответы/обсуждения ТОЛЬКО на русском. Без исключений.
- **09.08.2026 ~23:30** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **14-й день без сигналов** (27.07-09.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (1d 15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 жив. 2 ошибки: ночной NetworkError Bad Gateway 01:10 (transient, стандартное окно). dedupe: только BURNIE (96/115). GMGN OpenAPI read-only, trading disabled. AGENTS.md изменён (языковое правило). Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md.
- **09.08.2026 23:15** — chrono: 2026-08-09 evening — 14-й день без сигналов (`fcb6ff2`)

## 10.08.2026 — 15-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **15-й день без сигналов** (27.07-10.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (2d 15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 жив. 1 ошибка: ночной NetworkError Bad Gateway 01:10 (transient, стандартное окно обслуживания Telegram). dedupe: только BURNIE (96/115). GMGN OpenAPI read-only, trading disabled. AGENTS.md: правило #0 «ЯЗЫК» staged (добавлено 09.08, не закоммичено). GitHub: 0 коммитов за день. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md (staged).
- **10.08.2026 23:16** — chrono: 2026-08-10 — 15-й день без сигналов (`8b36b74`)

## 11.08.2026 — 16-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **16-й день без сигналов** (27.07–11.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (3d 15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 жив. 6 ошибок: NetworkError httpx.ReadError в 14:25 (transient, самовосстановился). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15). GMGN OpenAPI read-only, trading disabled. AGENTS.md и CHRONOLOGY.md staged (незакоммичены). Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md, ?? briefings/.
- **11.08.2026 23:16** — chrono: 2026-08-11 (`31fd915`)

## 12.08.2026 — 17-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **17-й день без сигналов** (27.07–12.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (4d 15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 жив. 6 NetworkError (httpx.ReadError в 01:22 — transient, стандартное окно обслуживания Telegram, самовосстановился). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15). GMGN OpenAPI read-only, trading disabled. GitHub: 0 коммитов за день (кроме авто-синка CHRONOLOGY). Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md, ?? briefings/.
- **12.08.2026 23:15** — chrono: 2026-08-12 (`9d41709`)

## 13.08.2026 — 18-й день без MSF-сигналов + секреты в vault

- **12:14–12:16** — Секреты MSF Listener вынесены в vault: `msf_listener.py` переписан на `SECRETS_DIR = ~/.hermes/secrets/rab9/` (`msf_offset.txt` + `msf_token.txt`). Файлы перемещены (`msf_token.txt` удалён из корня репо, `msf_offset.txt` в корне остался — туда пишет running-процесс). ⚠️ Листенер не рестартован после правки кода — PID 14392 работает на старом пути (offset в корне обновляется 23:14), новый путь активируется только после restart.
- **21:43** — `AGENTS.md`: подтверждено правило #0 «ЯЗЫК» (русский, без исключений) + новое правило #5 «CHRONOLOGY АВТОМАТИЧЕСКИ» (сдвиг нумерации 5→9). Не закоммичено.
- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **18-й день без сигналов** (27.07–13.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (5d 15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 жив. Ошибки листенера — только штатный long-poll timeout (`read operation timed out`, 7x за день) + 1x ночной 502 Bad Gateway 01:10 (transient). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15). GMGN OpenAPI read-only, trading disabled. Рабочее дерево: M AGENTS.md, M CHRONOLOGY.md, M msf_listener.py, ?? briefings/.
- **13.08.2026 23:16** — chrono: 2026-08-13 (`22be26f`)

## 14.08.2026 — 19-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle day. 0 MSF-сигналов — **19-й день без сигналов** (27.07–14.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (6d 15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 жив. Ошибки листенера — только штатный long-poll timeout (`read operation timed out`, 9x за день) + 1x SSL handshake timeout (21:53, transient). Core — 0 ошибок. dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15). GMGN OpenAPI read-only, trading disabled. Рабочее дерево: M AGENTS.md, MM CHRONOLOGY.md, M msf_listener.py, ?? briefings/.
- **14.08.2026 23:15** — chrono: 2026-08-14 (`bb41c60`)

## 15.08.2026 — enforced-оператор-слой RAB9

- **code_change** — Добавлен чистый stdlib-only слой `operators/` с `Verdict`/`CheckResult` и операторами destination, safety, verifier gate, config guard. Интеграция точечная: `msf_http.py` блокирует неразрешённый `TELEGRAM_GROUP_ID` до анализа и suppress при недоступном/REJECT verifier; `handlers.py/send_long_to_chat` блокирует произвольные chat_id; `loop_verifier.py` переведён с fail-open PASS на fail-closed REJECT в ветках unavailable/API error/format error/exception. Проверка: `/home/hermes-workspace/rab9/venv/bin/python -m py_compile ...` чисто; `/home/hermes-workspace/rab9/venv/bin/python -m unittest operators.tests.test_operators` — 18 tests OK. Systemd, `.env`, `config.py`, `magpie/`, `_archive/`, `loop_stops.py`, `structured_reflection.py` не трогались.
- **15.08.2026 15:44** — operator: зашить законы rab9 в enforced-код (operators/) (`5ba2d67`)
- **15.08.2026 23:15** — CHRONOLOGY agent: итог дня. День активный по коду — детерминирование профиля RAB9 завершено (enforced-слой `operators/`, 4 прохода Maker/Checker, детерминированный hard DROP = ровно 2 scam-факта `honeypot=fail`+`rugcheck=rugged`). 0 MSF-сигналов — **20-й день без сигналов** (27.07–15.08), мемы молчат. Инфраструктура стабильна: RAB9 Core PID 14391 (6d 15h uptime), MSF HTTP :8089 200 (127.0.0.1), MSF Listener PID 14392 жив. Ошибки core — 0. dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M, GMGN 10/15). GMGN OpenAPI read-only, trading disabled. Незакоммичено: `msf_listener.py` (secrets-миграция с 13.08 — listener НЕ рестартован, работает на старом пути), untracked `kpi_report.py` + `.kpi-proposal/` (KPI/E2E-отчёт). Рабочее дерево: M CHRONOLOGY.md (staged), M msf_listener.py, ?? kpi_report.py, ?? .kpi-proposal/, ?? briefings/.
- **15.08.2026 23:16** — chrono: 2026-08-15 — детерминирование operators/ завершено, 20-й день без сигналов (`12ed4f9`)
- **15.08.2026 23:16** — chrono: 2026-08-15 (auto-sync record 12ed4f9) (`5d1c647`)
- **15.08.2026 23:17** — chrono: 2026-08-15 (auto-sync record 5d1c647) (`27b7d92`)

## 27.08.2026 — 32-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle день. 0 MSF-сигналов — **32-й день без сигналов** (27.07–27.08); запись за 26.08 не была создана (пропуск, инфраструктура по логам 26.08 ошибок core не показывала). Инфраструктура стабильна: RAB9 Core active (PID 14391), MSF HTTP :8089 healthy (127.0.0.1), msf-listener active. Ошибки за 27.08: 2x Telegram NetworkError Bad Gateway 01:10 (transient, стандартное окно обслуживания, самовосстановился). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M). GMGN read-only, trading disabled. Рабочее дерево: незакоммиченные правки burnie_price_watch.py, burnie_sentiment_tracker.py, chart_analysis.py, radar_x.py, AGENTS.md (M) — изменений 16–25.08 не фиксировать как сегодня, даты правок не проверены.
- **27.08.2026 23:15** — chrono: 2026-08-27 — 32-й день без сигналов, закрыт пробел 26.08
- **16.08.2026 23:15** — chrono: 2026-08-16 (`753ff99`)
- **17.08.2026 23:16** — chrono: 2026-08-17 (`e190ef4`)
- **19.08.2026 04:00** — daily-sync: auto-commit (`c5c544a`)
- **19.08.2026 23:17** — chrono: 2026-08-19 — 24-й день без сигналов, listener secrets-миграция активирована (`7a2834b`)
- **20.08.2026 04:04** — auto-sync infra 20260820 (`2a39e16`)
- **20.08.2026 23:17** — chrono: 2026-08-20 (`52928a1`)
- **21.08.2026 08:52** — chrono: 2026-08-21 — закрыт инцидент msf-listener systemd vs фон (`40ff044`)
- **21.08.2026 08:55** — chore: CHRONOLOGY 21.08.2026 — msf-listener systemd vs фон инцидент закрыт (`a3326b0`)
- **21.08.2026 13:30** — feat: Grok манипуляции + breakout-фикс + price-watch крон (21.08) (`77349ac`)
- **21.08.2026 13:42** — chore: daily briefing 20.08 + CHRONOLOGY (feat 77349ac) (`0808974`)
- **21.08.2026 13:42** — chrono: 2026-08-21 — daily briefing commit (0808974) (`7215863`)
- **21.08.2026 23:17** — chrono: 2026-08-21 (`0531a80`)
- **22.08.2026 08:08** — fix(msf-listener): 409-защита getUpdates + архив мёртвого rab9.log (`3edd7d0`)
- **22.08.2026 23:17** — chrono: 2026-08-22 (`9332b24`)
- **23.08.2026 23:16** — chrono: 2026-08-23 (`3b7c010`)
- **24.08.2026 23:17** — chrono: 2026-08-24 (`eb2190d`)
- **25.08.2026 23:16** — chrono: 2026-08-25 (`634932d`)
- **27.08.2026 23:16** — chrono: 2026-08-27 (`46a31c2`)
- **28.08.2026 23:17** — chrono: 2026-08-28 (`a413c63`)
- **29.08.2026 23:17** — chrono: 2026-08-29 (`fe16cfa`)

## 30.08.2026 — 33-й день без MSF-сигналов

- **23:15** — CHRONOLOGY agent: idle день. 0 MSF-сигналов — **33-й день без сигналов** (27.07–30.08). Мемы молчат. Инфраструктура стабильна: RAB9 Core active, MSF Listener active (PID 2422530, uptime 1 неделя с 22.08), MSF HTTP :8089 200 (127.0.0.1). Ошибки: 6 transient в логе листенера (штатные long-poll timeouts), ошибок core — нет (journal err --since today: No entries). dedupe: только BURNIE (96/115 HIGH CONVICTION, MC $1.3M). GMGN read-only, trading disabled. Рабочее дерево: незакоммиченные M burnie_price_watch.py, burnie_sentiment_tracker.py, chart_analysis.py, radar_x.py, AGENTS.md (даты правок не подтверждены — не атрибутировать сегодняшнему дню).
- **30.08.2026 23:16** — chrono: 2026-08-30 (`4f4402a`)
- **31.08.2026 05:55** — chrono: 2026-08-31 + инфраструктурная карта (`f458c76`)
- **31.08.2026 23:17** — chrono: 2026-08-31 (`ca42935`)
- **31.08.2026 23:17** — briefing: 2026-08-31 (`a36cc46`)
- **01.09.2026 23:17** — chrono: 2026-09-01 (`6c21f90`)
- **02.09.2026 23:17** — chrono: 2026-09-02 (`7110bb8`)
- **03.09.2026 23:17** — chrono: 2026-09-03 (`ca5e22b`)
- **04.09.2026 23:17** — chrono: 2026-09-04 (`49345e9`)
- **05.09.2026 19:15** — docs: rollout CONTRACT INDEX GATE (05.09) — PROJECT_MEMORY_GRAPH.md 50стр (Codex/Grok VERIFIED) + Gate 0.5 в AGENTS.md (fence исправлен) + запись 05.09 в CHRONOLOGY; попутно staged chrono-запись 04.09 auto-процесса (`d727c27`)
- **05.09.2026 19:30** — docs: context.yaml session_start → PROJECT_MEMORY_GRAPH; INDEX.md указатель (sync rollout 05.09) (`06a6bb3`)
- **05.09.2026 23:17** — chrono: 2026-09-05 (`a118290`)
- **06.09.2026 10:58** — [drift-bootstrap] Spec Drift Gate v1.3.1: AGENTS.md секция + журнал (`a09133b`)
- **06.09.2026 11:52** — feat: волатильность в TA (σ 14д, тренд, day range) + скор и отчёт (`da0ef23`)
- **06.09.2026 12:29** — refactor: волатильность 3 горизонта 7/30/90д (среднесрок), day_range убран, архив до 126 свечей для 90д-базы (`7c65e40`)
- **06.09.2026 23:15** — CHRONOLOGY agent: итог дня. День кода — волатильность в TA (σ 14д, тренд, day range) feat `da0ef23` → рефактор на 3 горизонта 7/30/90д (среднесрок), day_range убран, архив до 126 свечей `7c65e40`. Spec Drift Gate v1.3.1 bootstrap (`a09133b`). 0 MSF-сигналов — **42-й день без сигналов** (27.07–06.09). Инфраструктура стабильна: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200 (127.0.0.1), ошибок core за сегодня нет. dedupe: только BURNIE. Рабочее дерево: M burnie_price_watch.py, radar_x.py (даты правок не подтверждены).
- **06.09.2026 23:16** — chrono: 2026-09-06 — волатильность 3 горизонта (7c65e40), 42-й день без сигналов
- **06.09.2026 23:16** — chrono: 2026-09-06 (`1150742`)
- **07.09.2026 03:18** — docs: брифинги 21.08-06.09 + research/log дампы (архив) (`98dffb5`)

- **07.09.2026** — cleanup: закоммичена работа Alikhan от 21.08 — buy_ratio (DexScreener txns h24, пороги 1.3/0.5) в burnie_price_watch.py, KOL-swarm warn (>=2 аккаунтов >=50k без disclosure) в radar_x.py (manipulation research); архив брифингов 21.08-06.09. Spec Drift Gate: интент-строки в журнал.
- **07.09.2026 03:19** — feat: buy_ratio BURNIE + KOL-swarm warn (manipulation research) (`86f78e4`)

- **07.09.2026** — корректировка: запись от 07.09 выше неверно атрибутирует код от 21.08 как «работу Alikhan». Фактически это работа самогo RAB9-отдела: 21.08 manipulation research (Grok) внедрён в код — buy_ratio, KOL-swarm (см. запись 21.08 и брифинги 21.08-06.09, каждый отмечал «не закоммичено»). Коммиты 86f78e4/1150742..86f78e4 — коммит этой работы, не чужой. Границ отделов не нарушение.
- **07.09.2026 04:17** — chrono: корректировка атрибуции кода 21.08 (RAB9-отдел, не Alikhan) (`dee054f`)
- **07.09.2026 23:15** — chrono: 2026-09-07 (`5346618`)
- **08.09.2026 23:19** — briefings: 2026-09-07, 2026-09-08 (`24aed6c`)
- **08.09.2026 23:19** — chrono: 2026-09-08 (`eaeb6d4`)
- **09.09.2026 05:19** — GWT rab9: пилот llm-intel — 6 сценариев, CI контур (`7af13e4`)
- **09.09.2026 05:20** — SDG: writeback 7af13e4 (`b88b7f8`)
- **09.09.2026 05:20** — SDG: writeback 7af13e4 (`e50d78f`)
- **09.09.2026 05:37** — GWT rab9: Checker FAIL fixes — CI deps, PR paths, map msf_template, THEN narrowing (`c9c7711`)
- **09.09.2026 05:37** — SDG: writeback c9c7711 (`7f9b9f1`)
- **09.09.2026 05:41** — GWT rab9: CI deps fix — pip requests python-dotenv (боевой FAIL 34315679190) (`f14d3bf`)
- **09.09.2026 05:41** — SDG: writeback f14d3bf (`351f1f1`)
- **09.09.2026 05:45** — GWT rab9: affected-probe — боевой прогон контура (`9e256ee`)
- **09.09.2026 05:45** — SDG: writeback 9e256ee (`ce9150e`)
- **09.09.2026 06:28** — fix(tests): structured_reflection — моки под neil_xbt_structured контракт (SignalAnalysis+JudgeVerdict); прод не тронут (`4ace068`)
- **09.09.2026 06:28** — SDG: writeback 4ace068 (`5612a96`)
- **09.09.2026 07:18** — GWT rab9: добавлен домен `reflection-loop` в openspec/GWT контур: карточка `openspec/specs/reflection-loop.md`, 3 scenario-маркера в `tests/test_structured_reflection.py`, mapping в `.ci/scenario_map.yaml`, workflow paths + deps `httpx pydantic`; `PROJECT_MEMORY_GRAPH.md` обновлён для нового домена. Проверка выполняется перед коммитом.
- **09.09.2026 07:19** — SDG: writeback 2014068 (`GWT rab9: домен reflection-loop — 3 сценария Maker/Judge`).
- **09.09.2026 07:19** — GWT rab9: домен reflection-loop — 3 сценария Maker/Judge (`2014068`)
- **09.09.2026 07:20** — SDG: writeback reflection-loop GWT SHA (`e690a8f`)
- **09.09.2026 07:21** — GWT rab9: `check_scenario_map.py` whitelist расширен `PROJECT_MEMORY_GRAPH.md`, потому что contract index обновляется по AGENTS gate и является repo-level/meta файлом, а не scenario-owned артефактом. Contract index update: not needed.
- **09.09.2026 07:22** — SDG: writeback 4d70514 (`GWT rab9: whitelist contract index в scenario completeness`).
- **09.09.2026 07:22** — GWT rab9: whitelist contract index в scenario completeness (`4d70514`)
- **09.09.2026 07:22** — SDG: writeback contract index whitelist SHA (`f4bef23`)
- **09.09.2026 07:37** — GWT rab9: Checker FAIL fixes — pytest-asyncio в CI, THEN-ассерты (pattern/issues), trap-уточнение (`a90656f`)
- **09.09.2026 07:37** — SDG: writeback a90656f (`65e1702`)
- **09.09.2026 07:40** — GWT rab9: sys.path-бутстрап в test_structured_reflection (боевой CI 34324886428) (`e0e84fc`)
- **09.09.2026 07:40** — SDG: writeback e0e84fc (`a1dc65d`)
- **09.09.2026 10:33** — CHRONOLOGY: writeback записи 09.09 (тираж GWT) (`b360c3f`)
- **09.09.2026 10:40** — CHRONOLOGY: SHA closure записи 09.09 (финал тиража GWT) (`3ab5cee`)
- **09.09.2026 11:03** — sync: daily infra sync 09.09 (`0943307`)
- **09.09.2026 23:18** — chrono: 2026-09-09 (`c9e1d26`)
- **09.09.2026 23:19** — SDG: SHA closure c9e1d26 (`c634dc5`)
- **10.09.2026 23:16** — chrono: 2026-09-10 (`a93fb4a`)
- **11.09.2026 23:19** — chrono: 2026-09-11 (`43d9658`)
- **11.09.2026 23:19** — SDG: writeback a93fb4a (`5761a50`)
- **12.09.2026 02:06** — docs: MGT-audit AGENTS.md 313→291 строк — вербозные шаги/примеры ужаты, правила сохранены (`439538c`)
- **12.09.2026 23:20** — burnie-tracker: день 48 без MSF-сигналов (мемы молчат); BURNIE $0.001403, MC $1.4M, liq не деградировал, 24h −5.3%, vol24 $114K (0.9× от 14д-средней), RSI 45.5, buy/sell 1.0; сентимент 22/1, фолловеры 23,113 (+63); вердикт СЛЕДИТЬ 71/100 — фаза затухания, зона накопления, разогрев начинается (rt_fresh от @BurnieSendersX). Код не менялся.
- **12.09.2026 23:16** — chrono: 2026-09-12 (`cb8c88b`)
- **13.09.2026 23:17** — chrono: 2026-09-13 (`c640b0f`)
- **14.09.2026 23:16** — chrono: 2026-09-14 (`14cce9c`)
- **15.09.2026 23:16** — burnie-tracker: день 51 без MSF-сигналов (мемы молчат); BURNIE $0.001407, MC $1.4M, 24h +5.3%, vol24 $214K (0.4× от 14д-средней), RSI 40.5, buy/sell 1.1; сентимент 21/0, фолловеры 23,250 (+37); катализатор — ретвиты свежего поста @BurnieSendersX (@lawyer4laws 32K fol); вердикт СЛЕДИТЬ 69/100 — боковик, зона накопления, разогрев начинается. Код не менялся.
- **15.09.2026 23:16** — chrono: 2026-09-15
- **15.09.2026 23:16** — burnie-tracker: день 51 без MSF-сигналов (мемы молчат); BURNIE $0.001407, MC $1.4M, 24h +5.3%, vol24 $214K (0.4× от 14д-средней), RSI 40.5, buy/sell 1.1; сентимент 21/0, фолловеры 23,250 (+37); катализатор — ретвиты свежего поста @BurnieSendersX (@lawyer4laws 32K fol); вердикт СЛЕДИТЬ 69/100 — боковик, зона накопления, разогрев начинается. Код не менялся.
- **15.09.2026 23:16** — chrono: 2026-09-15 (`218a508`)
- **15.09.2026 23:17** — briefings: 2026-09-15 (`d654843`)
- **15.09.2026 23:17** — SDG: SHA closure d654843 (briefings 2026-09-15) (`d2abd48`)
- **16.09.2026 23:15** — burnie-tracker: день 52 без MSF-сигналов (мемы молчат, 0 анализ-запусков за сутки); BURNIE $0.001334, MC ~$1.33M, 24h −4.19%, vol24 $75.9K (заметно ниже 14д-средней ~$214K вчерашних), liq $221K — стабильна; сентимент/фолловеры — см. вечерний отчёт трекера. Инфраструктура: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200. Код не менялся. Contract index update: not needed.
- **16.09.2026 23:51** — chrono: 2026-09-16 (`3711be8`)
- **17.09.2026 00:05** — briefings: 2026-09-16 (+10/13/14, scenario_map whitelist) (`2828bc6`)
- **17.09.2026 00:06** — SDG: SHA closure 2828bc6 (briefings 2026-09-16) (`dd1a7fa`)
- **17.09.2026 23:16** — chrono: день 53 без MSF-сигналов (мемы молчат, изменений за сутки нет — 0 записей до этого chrono-коммита). BURNIE по DexScreener $0.001265, 24h ≈ −2%; инфраструктура: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200. Код не менялся. Contract index update: not needed.
- **17.09.2026 23:18** — chrono: 2026-09-17 (`6a07143`)
- **17.09.2026 23:18** — SDG: SHA closure 6a07143 (`3d9d45e`)
- **18.09.2026 23:16** — burnie-tracker: день 54 без MSF-сигналов (мемы молчат, изменений за сутки нет — 0 записей до этого chrono-коммита); BURNIE по DexScreener $0.001587, 24h +10.5%, liq $259.7K (норма), vol24 $69K; инфраструктура: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200. Код не менялся. Contract index update: not needed.
- **18.09.2026 23:18** — chrono: 2026-09-18 (`a0346eb`)
- **18.09.2026 23:19** — SDG: SHA closure a0346eb (`9ebe4d0`)
- **19.09.2026 23:16** — burnie-tracker: день 55 без MSF-сигналов (мемы молчат, изменений за сутки нет); BURNIE по DexScreener $0.001336, 24h −9.98%, MC ~$1.30M, liq $226K (норма), vol24 $119K, buy/sell 430/451 (0.95); инфраструктура: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200. Код не менялся. Contract index update: not needed.
- **19.09.2026 23:16** — chrono: 2026-09-19 (`2d0641e`)
- **19.09.2026 23:17** — briefings: 2026-09-19 (`e4b8d69`)
- **19.09.2026 23:18** — SDG: SHA closure e4b8d69 (`a892c11`)
- **20.09.2026 23:20** — chrono: день 56 без MSF-сигналов (мемы молчат); BURNIE по DexScreener $0.001353, 24h −1.56%, MC ~$1.31M, liq $237.5K (норма), vol24 $63.4K, buy/sell 286/244 (1.17 — покупки слегка доминируют); инфраструктура: RAB9 Core active (PID 3575936, с 11.09 06:06), MSF Listener active (PID 3575937), MSF HTTP :8089 200 (healthy); core errors за 24ч — 0, listener — 4 transient long-poll; X API жив (whoami отвечает, не 402). Код не менялся. Contract index update: not needed.
- **20.09.2026 23:18** — chrono: 2026-09-20 (`48684c3`)
- **20.09.2026 23:19** — briefings: 2026-09-20 (`d22dc26`)
- **20.09.2026 23:19** — SDG: SHA closure d22dc26 (`5c86aa8`)
- **20.09.2026 23:19** — SDG: SHA closure 5c86aa8 (self) (`b5479a0`)
- **21.09.2026 23:15** — burnie-tracker: день 57 без MSF-сигналов (мемы молчат, изменений за сутки нет); BURNIE $0.001474, MC ~$1.4M, 24h +9.2%, vol24 $71K (0.1× от 14д-средней), RSI 42.3, buy/sell 1.1; сентимент 23/1, фолловеры 23,511 (+8); катализатор — свежая цитата @DeepBlueCrypto (62,702 fol) офиц. аккаунта, эвента 22.09 (debate window, +2 виральность); вердикт СЛЕДИТЬ 65/100 — фаза раздача/боковик у дна 90д-диапазона, разогрев начинается, SM не зашёл. Инфраструктура: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200, core err за 24ч — 0. Код не менялся. Contract index update: not needed.
- **21.09.2026 23:19** — chrono: 2026-09-21 (`b3f2a3b`)
- **21.09.2026 23:19** — SDG: SHA closure b3f2a3b (chrono+briefing 2026-09-21) (`19b5377`)
- **21.09.2026 23:19** — SDG: writeback 19b5377 (chrono 2026-09-21) (`eb04d74`)
- **21.09.2026 23:20** — SDG: writeback eb04d74 (self) (`566765c`)
- **21.09.2026 23:20** — SDG: writeback 566765c (self) (`7828ad6`)
- **22.09.2026 10:31** — SDG audit ghost fix: аудит 22.09 нашёл VIOLATION-GHOST fp f2d2a852 (consumed intent без строки в текущем журнале). Причина: коммит 19b5377 (21.09 23:19) перезаписал intent-строку 2026-09-21T23:16 НА МЕСТЕ closure-строкой вместо append (нарушение append-only; 19-20.09 closure добавлялся отдельной строкой). Фикс: строка восстановлена дословно (append), аудиторский скрипт не менялся — матчинг корректен, false positive исключён.
- **22.09.2026 10:33** — SDG: restore journal row 2026-09-21T23:16 (ghost fp f2d2a852 fix) (`84c4436`)
- **22.09.2026 10:33** — SDG: SHA closure 84c4436 (journal restore) (`b1728b6`)
- **22.09.2026 23:15** — burnie-tracker: день 58 без MSF-сигналов (мемы молчат, изменений за сутки нет); BURNIE $0.001493, MC ~$1.45M, 24h +1.2% (боковик у $0.00149 после +9.2% вчера), vol24 $77K, liq $259K, buy/sell 275/223 (1.2); сентимент/фаза — как вчера, катализаторов новых не зафиксировано. Инфраструктура: RAB9 Core PID 3575936 active (с 11.09 06:06 UTC), MSF Listener PID 3575937 active, MSF HTTP :8089 200 («healthy»), core err за 24ч — 0, listener — 13 штатных long-poll timeouts. X API жив (oauth2 whoami отвечает, не 402). GMGN read-only, trading disabled. Код не менялся. Contract index update: not needed.
- **22.09.2026 23:18** — chrono: 2026-09-22 (`05282dc`)
- **23.09.2026 23:16** — chrono: день 59 без MSF-сигналов (мемы молчат, изменений за сутки нет — 0 записей до этого chrono-коммита); BURNIE по DexScreener $0.001566, 24h +4.77%, MC ~$1.52M, liq $261K (норма), vol24 $214K, buy/sell 886/820 (1.08 — покупки слегка доминируют); инфраструктура: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200 («healthy»). Код не менялся. Contract index update: not needed.
- **23.09.2026 23:20** — chrono: 2026-09-23 (`be73f61`)
- **23.09.2026 23:21** — SDG: SHA closure be73f61 (chrono 2026-09-23) (`2777f23`)
- **24.09.2026 09:02** — аудит формирующих файлов (одобрено Сергеем): AGENTS.md D1-D5 (диск 62%, meme_score 115pts, RAB9_LLM=grok|deepseek, LOOP_PROGRESS удалён, мёртвые skill-ссылки заменены), SOUL.md D6-D8,D10 (MCP-имена, systemd-чеклист, дедуп идентичности, границы ~/.hermes), USER.md D9 (115 баллов). Бэкапы в /tmp/*.bak-*. Проверка: diff-сверка патчей, сервисы active, :8089 healthy.
- **24.09.2026 09:02** — AGENTS.md audit fixes D1-D5 + chrono (approved by Sergey) (`eaf24b0`)
- **24.09.2026 09:02** — SDG: SHA closure eaf24b0 (audit fixes) (`173c6c7`)
- **24.09.2026 09:03** — chrono: SDG closure eaf24b0 (auto-writeback) (`794ce68`)
- **24.09.2026 09:04** — chrono: closure 794ce68 (auto-writeback) (`b1db3f7`)
- **24.09.2026 09:16** — AGENTS.md: D3 residual — LLM backend canon: xAI напрямую + cron glm-5.3-flash (Nous Portal); аудит 24.09 approved (`b11ca6b`)
- **24.09.2026 23:20** — chrono: 2026-09-24 (`12629b3`)
- **24.09.2026 23:20** — SDG: SHA closure 12629b3 (chrono 2026-09-24) (`d1b389d`)
- **24.09.2026 23:21** — chrono: closure d1b389d (auto-writeback) (`1e2494c`)
- **24.09.2026 23:21** — chrono: closure 1e2494c (auto-writeback) (`e01b126`)
- **25.09.2026 23:16** — chrono: день 61 без MSF-сигналов (мемы молчат, изменений за сутки нет — 0 записей до этого chrono-коммита); BURNIE по DexScreener $0.001622, 24h −1.25%, MC ~$1.57M, liq $274K (норма), vol24 $150K (pumpswap, buy/sell 517/411 = 1.26 — покупки доминируют); инфраструктура: RAB9 Core active, MSF Listener active, MSF HTTP :8089 200, core errors за 24ч — 0. Код не менялся. Contract index update: not needed.
- **25.09.2026 23:17** — chrono: 2026-09-25 (`43180ab`)
- **25.09.2026 23:18** — SDG: SHA closure 43180ab (chrono 2026-09-25) (`bb3c473`)
- **27.09.2026 12:37** — ops: fleet boundary directive 27.09 (hard project boundaries) (`ad89459`)
- **29.09.2026 05:35** — ops(inventory 29.09): commit accumulated crons work + return cron scripts to git (reproducibility) (`86310b7`)
- **29.09.2026 05:35** — chore(inventory 29.09): remove dead root scripts, drop magpie gitlink, log cleanup (`5504c9b`)
- **29.09.2026 05:40** — ops: инвентаризация+уборка (директива владельца): удалены 8 мёртвых скриптов корня (~918 LOC, 5504c9b), magpie gitlink выведен из индекса (копия в hermes-backups), _archive/ и LOG_DUMP — в hermes-backups; крон-скрипты burnie_cron.sh и burnie_accum_watch.py возвращены в git (runtime-копии в профиле оставлены для совместимости путей jobs.json); uncommitted burnie_sentiment_tracker.py закоммичен (86310b7)
- **29.09.2026 05:36** — docs(chrono): inventory cleanup record 29.09 (`bcf6d6d`)
- **29.09.2026 05:39** — ci(inventory 29.09): whitelist removed dead scripts and returned cron scripts in scenario map checker (`4c3e67d`)
- **04.10.2026 12:19** — chore: finalize SHA closure 4c3e67d (inventory 29.09 staged work) (`35e09d8`)
- **04.10.2026 13:15** — docs(AGENTS.md): аудит 02.10 п.3 — редакция/сжатие 301→138 строк, дубли gates/ADR слиты, инварианты дословно (`fd01f3b`)
- **04.10.2026 13:15** — chore(SDG): SHA closure fd01f3b (AGENTS.md редакция 02.10) (`95ac3ff`)
- **04.10.2026 12:30** — docs(AGENTS.md): аудит 02.10 п.3 (одобрено владельцем, ретрай write одобрен Директором): редакция/сжатие 301→138 строк (−54%, fd01f3b). Слиты дубли: Gates #2/#4/#5/#6 ↔ ADR-правила 3/5/7/8; MoA ↔ Loop Engineering; Buzz 5-шагов+запреты+примеры ↔ один блок; Старт сессии ↔ CONTEXT GATE. Инварианты дословно: gates 0-8, operators-таблица, spec_drift_gate, fleet boundaries 27.09, секреты. Пуш: 4c3e67d..95ac3ff (включая closure-хвост 35e09d8). Проверка: wc -l, git push gwt зелёный.
- **04.10.2026 13:16** — docs(chrono): редакция AGENTS.md 02.10 (fd01f3b) record (`6abb4fd`)
- **06.10.2026 22:52** — chrono: статус после 04.10 (гэп 26.09–06.10: idle-дни, 0 MSF-сигналов, работы только в кронах). BURNIE-мониторинг 3/3 крона: accumulator watch (6/12/18/22 Бишкек, 4EMfevH3 копит +$160,892 накоплено, продаж 0, ср. входа $0.00208), price watch (±20%, каждые 4ч), sentiment tracker (08:00/20:00 Бишкек, вердикт 06.10 СЛЕДИТЬ 69/100, фолловеры ~24K, холдеры 9,822). С 04.10: cron-доставка в Telegram восстановлена оператором (секрет телеграм-платформы, origin-lane), AGENTS.md сжат 301→138 строк (fd01f3b/95ac3ff/6abb4fd, push 6abb4fd). Инфраструктура: RAB9 Core + MSF Listener active, :8089 200. MSF-сигналов нет — мемы молчат (день ~72). Дисциплина владельца (06.10): хронологию вести в день изменения.
- **06.10.2026 22:51** — docs(chrono): состояние 06.10 + drift intent (daily-audit RETURN) (`d357e6c`)
- **10.10.2026 06:52** — chore: remove dead .kpi-proposal/ (MGT-audit 09.10 L6; KPI/E2E cron removed 26.09 by owner) (`f36cfab`)
- **10.10.2026 06:52** — аудит MGT 09.10 (Hermes): L6 — `.kpi-proposal/` удалён (мёртв с 15.08, KPI/E2E-крон снят владельцем 26.09), коммит f36cfab. L8 — судьба e2e_*: файлов с именем e2e_* в репо и в AGENTS.md (обе версии, 301 и 138 строк) никогда не было; grep по git-истории AGENTS.md — 0 вхождений. Аудит 02.10 отмечал ✅ по KPI/E2E-контурy (kpi_report.py + .kpi-proposal/) — он не утерян редакцией 04.10, а dismantled 26.09 по решению владельца («ниразу не сработал, удаляй»). В AGENTS.md отдельная фиксация не требуется — контура больше нет. Contract index update: not needed (инфраструктурный артефакт, домен/инварианты не менялись).
- **10.10.2026 06:53** — docs(chrono): MGT-audit 09.10 L6/L8 evidence + SDG closure f36cfab (`35b8625`)
- **10.10.2026 06:56** — chore(.ci): whitelist .kpi-proposal/** (removed dead artifact, MGT 10.10) (`11a7309`)

| 2026-10-11T03:15 | Cleanup MGT-инвентаризация (одобрено владельцем «делай», READ-отчёт в шину 03:00): удалён мёртвый код structured_reflection.py + его тест + reflection-loop сценарии в scenario_map.yaml, разовые артефакты (grok-research 21.08, mascot/QR png, wallet report, birdeye prompt, grove.lock, .memory-engine/), community_sentiment.jsonl перенесён в data/ (патч путей в burnie_sentiment_tracker.py:38 + msf_analysis.py:440/683/812), requirements.txt приведён к фактическим зависимостям (added httpx/pydantic/requests-oauthlib/pytest, removed colorama), PROJECT_MEMORY_GRAPH.md и .ci/check_scenario_map.py почищены от openspec/reflection-loop ссылок. openspec/specs/llm-intel.md оставлен — живая GWT-карта llm-fallback. Проверено: pytest 18 passed, py_compile OK, check_scenario_map OK. НЕ тронуто: operators/, cabal_detector, wallet_intel, loop_verifier, systemd, кроны.
- **11.10.2026 03:15** — chore(cleanup): MGT inventory 11.10 — dead code/artifacts removed, sentiment jsonl to data/, requirements synced (`26b6730`)
- **11.10.2026 03:15** — docs(chrono): cleanup MGT 11.10 (26b6730) record (`c3382d3`)
- **11.10.2026 06:59** — docs(cdd): pumpportal-ingress spec v0.1 FROZEN + proposal + selection methodology (Researcher amendments) (`95c37c1`)
- **11.10.2026 06:59** — docs(drift): SHA 95c37c1 fill for pumpportal-ingress spec intent (`8671e5d`)
- **11.10.2026 07:25** — docs(cdd): pumpportal-ingress v0.2 (scope narrowed per review e61ce676) + analysis-filters draft + delta (`d712b79`)
- **11.10.2026 07:29** — docs(cdd): websockets dep pinned (16.0) in proposal + requirements (reviewer note) (`f375693`)
- **11.10.2026 07:42** — fix(cdd): review minors F-v02-1/F-v02-2 — websockets==16.0 pin, proposal write-scope aligned (`dc8ec47`)
- **11.10.2026 07:51** — docs(cdd): design fixes D1-D3 (to_thread+timeout, PPP_INGRESS_URL, per-line ack+rotation) (`6bc6f72`)
- **11.10.2026 07:55** — docs(cdd): pumpportal-ingress tasks.md (5 vertical tasks, quiz confirmed) (`ed9e71f`)
- **11.10.2026 08:00** — docs(cdd): tasks.md N1 fix (systemd MUST NOT wording) per review fd4f038c (`aac4d98`)
- **11.10.2026 09:46** — docs(cdd): spec v0.3 (subscription-liveness + ws-keepalive per whale-run) + design kit-fixes (`e28c2e8`)
- **11.10.2026 09:50** — feat(ingress): pumpportal_listener per spec v0.3 + GWT tests + systemd unit file (`854d4ad`)

| 2026-10-11T10:10 | Фича pumpportal-ingress ПРИНЯТА (CDD шаги 1-8, кит-прогон Ревьюэра): спека v0.3 FROZEN (subscription-liveness + ws-keepalive по агрегации китов), design+tasks ревью закрыты, имплементация pumpportal_listener.py + 7 GWT-тестов (suite 25 passed), live smoke 'subscription active' 0.5с, T5 — юнит pumpportal-listener.service установлен владельцем, MainPID 526279 active, subscription active в journalctl (10:09:25). SDG-интенты: 26b6730/95c37c1/d712b79/dc8ec47/6bc6f72/ed9e71f/e28c2e8/854d4ad. Остаточное: наблюдение 48ч (частота миграций, rate cap), фича 2 standalone-analyzer в backlog.
- **11.10.2026 10:09** — docs(chrono): pumpportal-ingress accepted — unit installed, active (T5 done) (`e3dd862`)
- **11.10.2026 11:12** — docs(cdd): feature 2 specs FROZEN (standalone-analyzer v1.0 + analysis-filters v1.0) + ADR-0001 + proposal (`7992df9`)
- **11.10.2026 11:25** — docs(cdd): standalone-analyzer design.md (Sink abstraction, /analyze, demolition plan) (`0b5bcd5`)
- **11.10.2026 11:29** — docs(cdd): design fixes D-A1..A5 (sink schema, to_thread, rotation, outcome criteria, import-guard) (`037310f`)
- **11.10.2026 11:30** — docs(cdd): standalone-analyzer tasks.md (7 vertical tasks, quiz confirmed) (`d295035`)
- **11.10.2026 11:33** — docs(cdd): tasks.md N1/N2 notes from review 7f997f9a (`a6dfa93`)
- **11.10.2026 13:13** — perf(x-api): sentiment tracker cut 14->5 calls/day (catalyst 25->20, quotes block removed, cron 2->1/day) (`68d28aa`)
- **11.10.2026 14:52** — docs(cdd): spec pair v1.1 harmonized (state machine, dedup semantics, safety priority, delivery contract) per whale-run (`dd91cc6`)
- **11.10.2026 14:57** — docs(cdd): design notes — health URL + explicit analysis-filters .env defaults (`3c5c43f`)
- **13.10.2026 12:10** — docs(chrono): session 11.10 records flush (staged 45h hygiene, директива) (`fc539bb`)
- **13.10.2026 12:13** — chore(ci): scenario-map whitelist for inventory 11.10 + CDD meta; llm-intel card-change override (`02758d2`)
- **13.10.2026 12:44** — docs(cdd): spec v1.2 (state machine canon, dedup at ANALYZED, SKIP=digest line, manual flag + outcome baseline) (`7dd722a`)
- **13.10.2026 12:58** — docs(cdd): tasks T3/T5 v1.2 updates (N1 dedup negative test, N2 rate-cap placement) (`f48cae7`)
- **13.10.2026 13:18** — feat(analyzer): standalone-analyzer per spec v1.2 — sink, state machine, /analyze, demolition T1-T6 (`a69d2b6`)
- **13.10.2026 13:19** — chore(ci): whitelist standalone-analyzer domain files (`f7b1f3e`)
- **13.10.2026 13:19** — docs(drift): SHA fill a69d2b6 (имплементация) + whitelist SHA (`5a1365a`)
- **13.10.2026 13:22** — chore(ci): whitelist additions (msf_http/config/msf_listener/.gitignore) (`b4602ae`)
- **13.10.2026 13:22** — docs(drift): SHA fill whitelist-2 (`dce1a5b`)
- **13.10.2026 13:22** — docs(drift): SHA fill a69d2b6 for имплементация (13:17) (`b269602`)
- **13.10.2026 17:15** — refactor(analyzer): rate-cap counter from persistent rate log (N1-minor hardening) (`c989542`)
- **13.10.2026 17:20** — fix(unit): run analyzer as hermes-user (delivery-reader file access) (`9d708f8`)
- **17.10.2026 12:06** — cdd: пин процесса cdd-suite v1.2.0→v1.4.0 (обязательная эскалация вне гейтов) (`e01f11a`)
- **17.10.2026 12:06** — docs(drift): SHA fill e01f11a for пин cdd-suite v1.4.0 (`392d31f`)
- **17.10.2026 12:10** — docs(chrono): CHRONOLOGY sync — 13.10 fix(unit) 9d708f8, 17.10 cdd-pin e01f11a/392d31f (`6245e03`)
- **18.10.2026** — простой: активных задач нет; analyzer active, миграции в t0-очереди, дайджест копится (окно 4ч/≥3). [факт, uptime-наблюдение]
- **18.10.2026 15:00** — инцидент доставки: sentiment-отчёт отработал ok, но ушёл в недоставляемый канал 'telegram' (боты удалены 11.10). Исправление: delivery → origin (18.10 13:15; применилось к следующему запуску), отчёты 15:00 вручную доставлены владельцу файлами. Урок: крон-доставку проверять после смены платформы. [факт, cron list]
- **18.10.2026** — политика X API (директива владельца 11.10): sentiment 2 прогона/день (3,15 UTC) × 5 вызовов = 10/день (было 14): catalyst 25→20, quotes-блок удалён. delivery восстановлен на telegram→origin, затем владелец вернул 2/день. [факт, коммит 68d28aa, cron 59d37ee6a323]
- **19.10.2026 04:38** — ночной аудит (директор): пробел хронологии 17-19.10 закрыт этой записью; простой зафиксирован одной строкой.
- **19.10.2026 04:38** — docs(chrono): 18-19.10 gap fill — delivery incident, X API policy, простой (`d1f99a2`)

- **2026-10-19T08:58** — docs(recheck): ре-чек после 9d708f8 (analyzer as hermes-user): pytest 30/30 green (0.38s), pumpportal-listener active 4ч+ (MainPID 1267982), rab9-analyzer active. НАЙДЕНО: msf-listener.service и rab9-crypto-hermes.service краш-лупят каждые 5с — их ExecStart указывает на несуществующие msf_listener.py / rab9_bot.py (остатки рефакторинга a69d2b6 13.10, когда handlers/alerts → analyzer_main). Юниты владелец-установленные — решение (disable/удалить/перенацелить) за владельцем. Рекомендация Директора: systemctl --user disable --now оба (или root systemctl), если мосты не нужны — их функции покрыты analyzer.
- **19.10.2026 08:59** — docs(recheck): post-9d708f8 — pytest 30/30 green, units active; 2 stale units crash-looping (dead entrypoints from a69d2b6 refactor) — owner decision (`b4f6bfc`)

- **19.10 09:07 UTC** — ops(units): по команде владельца отключены стейл-юниты msf-listener.service и rab9-crypto-hermes.service (disable --now; ExecStart на несуществующие msf_listener.py/rab9_bot.py — остатки рефакторинга a69d2b6). Верифицировано: inactive+disabled, 0 рестартов после 09:06:59, лог-шум каждые 5-10с прекращён. Юнит-файлы остались в /etc/systemd/system/ — откат: systemctl enable --now <unit> (после восстановления entrypoints). Активный контур rab9: pumpportal-listener + rab9-analyzer (оба active).
- **19.10.2026 09:07** — ops(units): disable stale msf-listener + rab9-crypto-hermes (dead entrypoints from a69d2b6 refactor), owner-approved; reversible via systemctl enable (`96fa43b`)
- **20.10.2026 03:31** — docs(drift): platform-lane restored by operator — crons back to no-agent/origin (`333a89e`)
- **20.10.2026 18:15** — fix(accum): snapshot path to data/ (stale-since-25.09 bug) (`da8e113`)
- **21.10.2026 03:05** — eval-gate: kind=service deploy-gate (fleet standard eval-gates, 20.10) (`eecb119`)
- **21.10.2026 03:06** — eval-gate fix: resolve module paths from __file__ (runner cwd = eval dir) (`8dea5eb`)
- **21.10.2026 03:09** — eval-gate: REQUIRED list = live core (post-13.10 refactor reality) (`61fd46d`)
- **21.10.2026 03:28** — fix(x-api): adapt queries to Free tier (single-term + retweets_of), 401-retry in run_xurl (`7737b76`)
- **21.10.2026 03:44** — chore(ci): whitelist eval-gate artifacts (director mandate 20-21.10) (`0ca6c7e`)
- **21.10.2026 05:02** — fix(x-api): remove Free adaptation — full operator queries restored (Pay-Per-Use reactivated) (`0106153`)
- **21.10.2026 13:05** — fix(accum): retry on gmgn 429 IP-rate-limit (35s backoff x3) (`09a5f13`)
- **21.10.2026 13:07** — docs(drift): spread gmgn tick windows (accum :30) per director sweep (`6d9b0cb`)
- **21.10.2026 15:09** — fix(x-api): 401 retry patience 5x10s (billing glitch window) (`55beb03`)
- **22.10.2026 02:36** — fix(x-api): Free adaptation back (stable 401 on operators) + P1 wallet-watch ontology (`b3641cf`)
- **22.10.2026 07:09** — feat(wallet-watch): dual subscription + wallet events to sink (v1.0) (`55e7556`)
- **22.10.2026 07:10** — docs(drift): SHA fill wallet-watch (`75f8c5e`)
- **22.10.2026 07:10** — chore(ci): whitelist wallet-watch config paths (`274119d`)
- **22.10.2026 07:11** — fix(unit): pumpportal-listener as hermes-user (`6837e55`)
- **22.10.2026 07:14** — fix(wallet-watch): accountTrade requires funded PPP key — churn guard, PPP_API_KEY env (`48b9743`)
- **22.10.2026 08:11** — fix(wallet-watch): full key 206 chars + case-insensitive ack (2/2 subscriptions live) (`5d5a4f0`)
- **22.10.2026 08:17** — fix(tests): wallet tests write to tmp journal (test pollution cleaned) (`b19f83e`)
- **22.10.2026 08:19** — fix(tests): BASE_DIR monkeypatch in wallet test (`5f1d145`)
- **22.10.2026 08:41** — feat(radar+wallet): P1 wallet-watch v1.0 + P2 accumulation-radar v1.0 (`6f1b500`)
- **22.10.2026 08:41** — docs(drift): SHA fill 6f1b500 (`34a5335`)
- **22.10.2026 08:47** — fix(radar): live price in alert, metrics used, api-key masked in log (`f4e14e6`)
- **22.10.2026 11:19** — fix(deploy): scripts/deploy.sh приведён к живой архитектуре standalone-analyzer (эскалация rab9, решение владельца «восстанови/удали на своё усмотрение» → restore): бэкап/линт = живое ядро (analyzer_main, msf_http, cabal_detector, wallet_intel, burnie_sentiment_tracker = scorer REQUIRED), рестарт rab9-crypto-hermes (disabled 19.10) → rab9-analyzer.service; health :8089 и smoke проверены живыми, eval-gate PASS; sha заполняется в spec_drift_log
- **22.10.2026 11:21** — fix(deploy): deploy.sh to standalone-analyzer era — live core backup/lint, restart rab9-analyzer.service (`7000952`)

- **24.10.2026 02:00** — fix(docs): AGENTS.md вычищены призраки GULAG/Alikhan (отделы удалены 21.10): правило «раздельно с Алиханом» удалено (gates 7-8 → 6-7, делег-ссылка → gate #7), boot-шаг 2 «Арсенал Hermes.md» убран (файла нет в vault, find=0), пример адресации @Project-GULAG → @Project-robot-man, «Самотест и раздельно с Алиханом» → «Самотест». Vault-зеркало 20_Projects/RAB9 пересинкано, md5 ok. Contract index update: not needed (домены/инварианты не менялись).

- **24.10.2026 02:02** — docs: purge GULAG/Alikhan ghosts from AGENTS.md (отделы удалены 21.10): rule «раздельно с Алиханом» out (gates 7-8→6-7), boot Арсенал ref out, пример → @Project-robot-man (`bf831fe`)
- **24.10.2026 02:02** — docs: CHRONOLOGY — 24.10 MGT ghost-purge entry (sha-fill bf831fe) (`fbed8ce`)
- **24.10.2026 02:07** — chrono: fix sha-fill collision with drift_commit auto-chrono (unsplit line, empty sha parens) (`cc315ad`)
- **26.10.2026 04:02** — fix(analyzer): digest_timer busy-loop — sleep + инкрементальный byte-offset read (`7e7f7f0`)
- **26.10.2026 18:52** — fix(sentiment): CATALYST_QUERY retweets_of -> bare handle (X Free tier 401 on advanced operators, 26.10) (`a278c1f`)

- **27.10.2026 08:30** — ops(cron): доставку всех 3 BURNIE-кронов переключили local→telegram (владелец «почему отчёты не приходят»); у 59d37ee6a323 настройка позже слетела в buzz — Hermes-аудит 28.10 (в профиле rab9 нет telegram-платформы, delivery_failed с 28 прогонов); окно 26–28.10 отчёты дублировались владельцу вручную в чат
- **27.10.2026 15:00** — research(sm): полный прогон 25 кошельков accum-watch (GMGN, RPC 429) — 14 найдено, все в плюсе, продаж 0; топ-1 4EMfevH3 4.49%→6.87% (+$179K, крупнейшая докупка за историю наблюдений); новые SM: 6YtSGY75y +$44K, Hd6ppNBaAW +$31.5K; единственный продавец EHg7Bstm9y (бандлер) перекрыт топ-1
- **28.10.2026 10:30** — ops(credits): X API баланс $1.68 (Auto Recharge off), xAI $7.34 — владельцу показаны обе консоли; решение по пополнению за ним, кроны продолжают с частичными 401
- **28.10.2026 12:27** — chrono: 26-28.10 ops/sm/credits entries (backfill 41h gap per Hermes audit) (`d818063`)
- **29.10.2026 03:45** — feat(sentiment): noise-catalyst filter — non-crypto accounts don't inflate virality (29.10, решение Сергея) (`6d454bf`)

- **29.10.2026 09:30** — feat(sentiment): noise-catalyst filter (решение Сергея «отчёт не раздувает реальность»): не-крипто аккаунты (mtntallpaul, MAGA/gun-rights, RT сатиры по своей теме) исключены из virality-скоринга — атрибуция 27.10 показала их RT не двигают цену (h1 −7.5%); в отчёте помечаются «шумовой сигнал». Self-test: noise-only virality=0 (было 9), с реальным крипто-KOL = 15 (`6d454bf`)
- **29.10.2026 03:45** — chrono: 29.10 noise-catalyst filter entry (`c94a7e4`)
- **29.10.2026 04:14** — feat(accum): auto-enroll new whales (>=0.9% + net>=$10K) + GMGN field normalization (29.10) (`94078d6`)

- **29.10.2026 10:30** — feat(accum): снапшот переснят 29.10 (25→36 кошельков: 15 carry + 11 new-20261029 + 10 dropped-out); скрипт теперь АВТОПОПОЛНЯЕТ watch новыми китами (≥0.9% саплая + net-buy ≥$10K) — решение Сергея «осень, реагировать быстро»; нормализация инвертированных полей GMGN address/account_address (двойной ключ by_addr + dedupe). Бэкап старого снапшота: data/burnie_accum_watch.snapshot-20260925.json.bak
- **29.10.2026 04:14** — chrono: 29.10 accum snapshot rebuild + auto-enroll (`435c930`)
- **01.11.2026 19:23** — fix(accum): sort None pct guard (29.10) (`34c3d04`)

- **02.11.2026 08:20** — ops(tg-delivery): сентимент 03:00 снова delivery_failed — найден корень: профильный config.yaml ПЕРЕЗАПИСАН 01.11 17:58 (при рестарте gateway 17:46): ужат 96→60 строк (потеряны deepseek-list, формат plugins) + добавлен telegram: enabled: false. Минимальный фикс: enabled→true (токен в .env с 28.10). Верификация: tg enabled=True, token=True, home=-1004425561477, connected=[buzz,telegram]. Подозрение на сбойный config-rewrite при рестарте — Hermes доложен.
- **02.11.2026 12:12** — chrono: 02.11 tg-delivery root cause (config rewrite 01.11 17:58 disabled telegram) (`0885751`)
- **04.11.2026 15:12** — feat(sentiment): event-as-exit filter — pumped-into-event penalizes virality -4 instead of calendar bonus (29.11 lesson, решение Сергея) (`9d034f7`)

- **04.11.2026 16:30** — feat(sentiment): event-as-exit filter (решение Сергея, урок цикла 25.09–01.11): если полит-событие ±3д И цена разогнана к нему (7д > +15% или 24ч > +10%) — виральность ШТРАФУЕТСЯ −4 вместо календарного бонуса; в отчёте строка «⚠️ EVENT-AS-EXIT: окно выхода китов». Кейс-обоснование: топ-1 слил 65M (01.11 18:48, 10 минут) за 2 дня до огласования, в пик предвыборного пампа, в убыток против средней $0.00173 — событие было окном ликвидности, не ставкой. Self-test: с катализатором virality 11→6, флаг в отчёте. (`см. git log`)
- **04.11.2026 15:13** — chrono: 04.11 event-as-exit filter entry (`b416195`)
- **07.11.2026 07:37** — fix(accum-watch): RPC-фолбэк холдов + честный accum-блок в отчёте (топ-копатель вышел 6.87%->0.94%, gmgn 429 слепнет) (`340db0e`)

- **07.11.2026 08:50** — fix(wallet-watch) по запросу Сергея «посмотри что у нас с кошельками»: (1) gmgn-cli на VPS в жёстком 429 → accumulator watch с 03.11 слеп, алерты не срабатывали (в т.ч. на слив 01.11); (2) RPC-замер 37 кошельков (0 fail): прямые балансы 19 кошельков старой когорты = 0 (на GMGN-модели токены лежат на отдельных торговых аккаунтах, поэтому один лишь адрес-замер не доказательство — кроме топ-1, где холд-аккаунт 7YeCaAqh проверен отдельно: 64.96M → 8.57M = 0.88→0.94%); (3) ФИКС: scripts/burnie_accum_watch.py → measure_holdings() (RPC-фолбэк по holding_owner, алерт «🔴 КИТ ВЫШЕЛ» при падении холда >50%) + last_gmgn_data_utc; burnie_sentiment_tracker.py → _accum_watch_note() больше не пишет «продаж 0» хардкодом, показывает возраст данных и выход топ-копателя. Проверено прогоном: «холд 6.87% → 0.939%».
- **07.11.2026 07:37** — chrono: 07.11 wallet-watch fallback + honest accum block (`7dee26a`)
- **07.11.2026 09:10** — КОРРЕКЦИЯ к записи 08:50: замер «все 19 кошельков когорты = 0, сумма 3.13%» был АРТЕФАКТОМ — измерял прямые адреса, а токены лежат на торговых аккаунтах (GMGN-модель). Резолв холд-аккаунтов (join по отпечатку net/sells, 26/37 совпало) дал верную картину: **когорта держит ≈19.1% саплая (снапшот 22.96%)**, из них просадка целиком от топ-1 (6.87% → 0.96%), остальные ПЛОСКО или слегка вверх. В снапшот записаны holding_owner/holding_pct для 24 кошельков → RPC-фолбэк в burnie_accum_watch.py меряет холд каждого без GMGN (проверено: 24/24 измерены, алерт только по топ-1).
- **07.11.2026 07:40** — fix(wallet-watch): resolve holding accounts (join by net/sells fingerprint) — cohort holds 19.1% not 3.13%; RPC fallback per wallet (`037edbd`)
- **08.11.2026 01:25** — fix(cron-scripts): accumulator watch крутил УСТАРЕВШУЮ копию. Планировщик резолвит cron-скрипты ТОЛЬКО внутри HERMES_HOME/scripts/ (профиль rab9 → ~/.hermes/profiles/rab9/scripts/), а там с 28.09.2026 лежала копия 5069 б — без ретраев на gmgn-429, без RPC-фолбэка холдов, без авто-энролла китов; её снапшот был свой (25 кошельков, 25.09). Все фиксы (09a5f13, 94078d6, 435c930, 340db0e) лежали в ~/rab9/scripts/ — файле, который крон НЕ читает. Итог: тик 07.11 17:30 — слепой (в Telegram ушла только строка «gmgn 429 RATE_LIMIT»), авто-пополнение и RPC-фолбэк в кроне не работали никогда. ФИКС: профильные burnie_accum_watch.py и burnie_sentiment_tracker.py заменены тонкими шимами (runpy.run_path на каноничный файл в ~/rab9) — единый источник кода; старые копии сохранены как .bak-stale-20260928 / .bak-stale-20260906, старый снапшот — scripts/data/burnie_accum_watch.json.stale-20260925.bak. Плюс дедуп алертов: один выход кита = один алерт (флаг exit_alerted, иначе «КИТ ВЫШЕЛ» повторялся бы 4×/день); снапшотная база pct НЕ трогается — её читает сентимент-блок. Проверено: прогон шима ровно как из крона дал реальный отчёт (цена $0.0004784, MC $454,747, 24/37 холдов измерены RPC), повторный прогон — тишина, _accum_watch_note() по-прежнему пишет «ТОП-КОПАТЕЛЬ ВЫШЕЛ: 6.87% → 0.939%».
- **08.11.2026 01:26** — fix(accum-watch): dedupe whale-exit alerts (exit_alerted flag) — cron ran stale profile copy; intents logged (`fa6b866`)
- **08.11.2026 15:20** — research(x-api): изучено объявление X Developer Platform «X API PPU — Expansions Update» (devcommunity.x.com/t/.../279110, 23.10.2026, 1 пост, 1993 просмотра): с **22.11.2026** объекты, приходящие через expansions (includes), начинают ТАРИФИЦИРОВАТЬСЯ на Pay-Per-Use — Post $0.005, User $0.010, Media $0.005, Poll $0.005, Place $0.005 (раньше были бесплатны). Замер на нашем ключе (проба max_results=10, стоимость ~$0.16): 10 постов → 7 user-объектов (author_id) + 8 referenced-постов, т.е. на 1 пост +0.7 user и +0.8 referenced. Наш расходный вызов — `run_x_search_raw(CATALYST_QUERY, CATALYST_MAX_RESULTS=20)` в сентимент-трекере (2×/день): $0.10 → $0.32 за вызов, +$0.22 за тик, ~+$0.44/день (~+$13/мес), т.е. рост ~+45% к текущему $0.98/день. Полезная часть expansion — только user (вес аккаунта: followers/verified, includes.users); `referenced_tweets.id` код НЕ использует (тип ссылки берётся из поля tweet.fields.referenced_tweets) — кандидат на снятие: экономит ~$0.08/тик. Цикл 18.10–18.11 заканчивается ДО изменения; первый затронутый цикл — 18.11–18.12 (баланс $1.68, Auto Recharge OFF). Решение по триму — за владельцем (обсуждение до кода).
- **08.11.2026 15:09** — chrono: X API PPU expansion billing from 22.11 — measured impact on catalyst scan (+45%/day), referenced_tweets.id unused (`5354881`)
- **08.11.2026 15:25** — perf(x-api) по решению владельца («да» на предложение): с 22.11 PPU тарифицирует expansion-объекты, поэтому в `run_x_search_raw` снято неиспользуемое расширение `referenced_tweets.id` (тип RT/quote берётся из `tweet.fields.referenced_tweets`) и `CATALYST_MAX_RESULTS` 20→15; то же расширение убрано в fallback-скане `radar_x.py`. Проверено живой пробой: `posts=15, users=7, referenced_expanded=0` (было 8 referenced на 10 постов), rc=0. Цена вызова по новому тарифу: было $0.32 → стало ~$0.18 (20 постов+14 user дали бы $0.24; на 15 — $0.075 постов + $0.07 user). Глубина окна поиска 15 постов ≈ 9.3 мин против ≈12.4 мин на 20 (замер по snowflake-id) — потеря ~3 минут хвоста, принято владельцем. Откат: вернуть `referenced_tweets.id` в обе строки `expansions` и `CATALYST_MAX_RESULTS = 20`.
- **08.11.2026 15:12** — perf(x-api): drop unused referenced_tweets.id expansion + CATALYST_MAX_RESULTS 20->15 (PPU expansion billing from 22.11) (`d505a77`)
- **08.11.2026 23:35** — feat(accum-watch): радар распределения (решение владельца 08.11, «да» на предложение). Добавлено: `detect_package_transfers()` — событие «перевод пакета» (transfer_in ≥0.5% саплая, окно 72ч, дедуп по tx_hash, журнал `transfer_seen` в снапшоте) и групповой признак «РАСПРЕДЕЛЕНИЕ ПАКЕТА» (один источник → ≥3 кошелька, сумма ≥1% саплая) как ранний сигнал подготовки к сбросу. Авто-энролл больше не зачисляет bundler-кошельки и адреса без покупок (только transfer_in). Плюс holders теперь тянется один раз на прогон (меньше gmgn-запросов → меньше 429). Найдено при проверке на реальных данных: снапшотный `supply` в raw-единицах, а суммы GMGN — в UI-единицах, из-за чего доли выходили в 10^6 раз меньше и порог не срабатывал никогда; введён `TOKEN_DECIMALS=6`. Проверено: 5 unit-тестов (порог, дедуп, групповой признак, окно, отсев энролла) + прогон на реальном payload GMGN с окном 60 дней — находит 3 настоящих перевода (1.001%, 1.036%, 1.046%), в рабочем окне 72ч тихо. E2E через шим: rc=0, снапшот обновлён, тик тихий.
- **08.11.2026 23:32** — feat(accum-watch): package-transfer radar (transfer_in >=0.5%, distribution grouping) + skip bundler/transfer-only in auto-enroll; fix raw-vs-UI supply units (`eef1241`)

- **12.11.2026 00:45** — feat(accum-watch) по двум одобрениям владельца 12.11 («1 да 2 да»). (1) Живой supply: снапшот 25.09 держал 969 651 601.137694, реальная supply по RPC — 937 806 139.335245 (сожжено 31.85M), поэтому ВСЕ доли саплая в отчётах вотча были занижены на 3.4%; добавлен `fetch_live_supply()` (RPC getTokenSupply, фолбэк на снапшот) и поле `supply_updated_utc`. Базы кошельков переведены из процентов в токены (`base_tokens`, `BASE_SUPPLY_UI_AT_BASELINE=969651601.137694`) — решение «кит вышел» принимается по токенам, а не по процентам: при сжигаемом supply проценты между тиками несравнимы. (2) Детектор сжиганий: `scan_wallet_burns()` (BurnChecked + pre/postTokenBalances), `detect_burns()` — событие «🔥 СЖИГАНИЕ» с дедупом по tx_hash (журнал `burn_log`, счётчик `burn_total_tokens`, троттлинг 4ч на кошелёк), `_classify_drop()` отличает печь от сброса: кошелёк проекта (`BURN_WATCH_WALLETS` = 7YeCaAqh…, у него по GMGN продаж $0 за всю историю) → всегда «печь», прочие — если ≥50% просадки ушло в сжигание. Повод: алерт «Burnie Senders Buy» 12.11 00:11 (покупка 8 238 661 BURNIE за 97.087 SOL) — через минуту тот же кошелёк сжёг 11 575 437 BURNIE (tx 3hCPhUEb…), и без этого детектор выхода прочитал бы сжигание как «КИТ ВЫШЕЛ»; рядом в том же кошельке — `TransferCreatorFeesToPump` (+164.87 SOL creator fees), то есть печь работает на комиссиях проекта. Плюс: единый RPC-хелпер `_rpc()` с ретраями (переведён и `measure_holdings`), в алерте ДОКУПКА показывается текущая доля и пометка «кошелёк проекта (печь): выкуп уходит в сжигание, не в холд»; существующий флаг выхода топ-1 переклассифицирован в `kind=burn`. Проверено: 15 unit-проверок (живой supply, дедуп журнала, окно атрибуции, классификация просадки, живое сжигание на цепи, обе ветки `measure_holdings`, миграция базы) — все PASS; E2E через профильный шим: rc=0, алерт «🔥 СЖИГАНИЕ 11,925,803 BURNIE ≈ $10,757 — 1.27% саплая, 2 tx», повторный прогон тихий (дедуп), снапшот: supply=937806139335245, burn_log 2 tx, топ-1 cur_tokens 10 671 868.68 (сходится с ончейном). Откат: вернуть снапшотный supply, снять `BURN_*`/`detect_burns`/`_classify_drop` и вернуть процентное сравнение в `measure_holdings`.
- **12.11.2026 00:42** — feat(accum-watch): live supply via RPC + burn detector (project furnace) instead of false WHALE-EXITED; token-based baselines (`e864d4d`)
- **12.11.2026 00:42** — chrono: live supply via RPC + burn detector (e864d4d) (`ece65e0`)

- **12.11.2026 16:33** — fix(accum-watch + sentiment) по «да» владельца 12.11. Повод: алерт 01:30 «📦 ПЕРЕВОД ПАКЕТА: AeT2Y5Xf… получил 1.194% саплая переводом от FSuJyxwj…» — проверка по цепочке показала, что в той транзакции (12.11 00:56, tx dfTsNtwN…) было 1 000 токенов (пыль), а пакет 1.157% (10 849 685) кошелёк `AeT2Y5Xf…` КУПИЛ в пуле 11.11 17:46 за 45.61 SOL (≈$3 810 по $0.0003512 — зона дна, за 36 мин до поста Маска): токены вышли из аккаунтов пары `5tYFviFW…` и пула Meteora `EgGACLzNtv…`; в 21:38–21:39 тот же пакет переехал на `FSuJyxwjYYVyzHDGpownZLZwEZXuZLxpejCGmrpYF99h` (100 + 10 849 585), обе транзакции подписаны третьим адресом `6Lp3bb2S2B5w…` — одна рука; в 00:56 обратно 1 000 (пыль). Причина ошибки: GMGN отдаёт НАКОПЛЕННУЮ сумму (`history_transfer_in_amount`) и приклеивает её к последней транзакции перевода. ФИКС 1 (радар): новая `classify_transfer_tx()` берёт сумму, сторону и подписанта из pre/postTokenBalances самой транзакции; своп (в accountKeys есть пара/пул, константа `AMM_ACCOUNTS`) классифицируется как покупка и БОЛЬШЕ НЕ выдаётся за «распределение пакета»; в алерте — реальное число токенов/доля и пометка «перевод подписан третьим адресом — одна рука/бот»; защита `TRANSFER_VERIFY_CAP=12` от лавины RPC. ФИКС 2 (сентимент-отчёт): строка «ТОП-КОПАТЕЛЬ ВЫШЕЛ из позиции» больше не печатается по кошельку-печи (флаг `exit_alerted.kind=burn`) — вместо неё проверяемое: «печь выкупает с рынка и жжёт: в журнале сожжено 11 925 803 (BurnChecked); саплай упал с 969 651 601 до 937 805 060 (−31 846 541, 3.3%). Продаж у него нет — дефляция, а не выход в рынок»; «топ-копатель» теперь выбирается среди кошельков БЕЗ флага печи (раньше им был кошелёк проекта: выкуп в холд не остаётся), просадка холда печи не выдаётся за сжигание целиком (часть токенов она перераспределяла); в снапшот добавлено поле `supply_ui_at_baseline`. Проверено на РЕАЛЬНЫХ транзакциях: 15 проверок в `test_pkg_fix.py` — своп распознан как рынок (10 849 685), у отправителя −10 849 585, у получателя +10 849 585 c `one_hand=True`, алерт содержит `10,849,585 = 1.157%` и НЕ содержит 1.194%; пыль 1 000 и покупка в пуле алертов не дают; повторный прогон тихий (дедуп по tx_hash). E2E через профильный шим: rc=0, тик тихий, снапшот обновлён. Откат: вернуть накопленное поле GMGN (`history_transfer_in_amount` + `token_transfer_in.tx_hash`) и ветку «shrunk» в `_accum_watch_note()`.
- **12.11.2026 16:32** — fix(accum-watch): package-transfer amount from on-chain pre/post balances, swap vs wallet transfer (`AMM_ACCOUNTS`), one-hand signer note; fix(sentiment): furnace burn is not a whale exit, top accumulator excludes project wallet
- **12.11.2026 16:32** — fix(accum-watch): package-transfer amount from on-chain pre/post balances, swap is not distribution; fix(sentiment): furnace burn is not a whale exit (`eac35cf`)
- **12.11.2026 16:32** — spec-drift: close 2026-11-12T16:30 intent (eac35cf) (`b8c2e47`)
- **12.11.2026 16:37** — style(sentiment): collapse double space in accumulation line; fix log timestamps (`798c938`)
- **18.11.2026 06:15–06:50 (Бишкек)** — feat: ВТОРОЙ токен под наблюдением — CLAUDIA, отдельный мультитокенный контур (BURNIE-скрипты не тронуты). Повод: прямое указание владельца 18.11 «нужно взять под наблюдение еще один токен 2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM»; существующий мониторинг заточен под один минт (sentiment/accum-watch/price-watch), поэтому сделал независимый скрипт `scripts/token_watch.py` (stdlib, read-only) + профильный шим `~/.hermes/profiles/rab9/scripts/token_watch.py` (runpy, канон шимов от 07.11) + крон `b4b6d759bcb1` (*/15, no_agent, deliver=telegram). Что меряет за тик: DexScreener по ВСЕМ парам (цена по самой ликвидной, суммарные ликвидность и объём 24ч/1ч, число пар и DEX, покупки/продажи 24ч) + Solana RPC (живой саплай getTokenSupply, права mint/freeze один раз). Алерты: движение цены ±15% за час и ±50% за сутки, слив ликвидности ≥15% за сутки, всплеск объёма ×5 к среднему часу, перевес продаж (покупок/продаж <0.5 при объёме ≥$500 тыс.), изменение саплая ≥0.5% (сжигание/допечатка), размножение пар (+3 за сутки — в нашем пайплайне это признак кабала: по CLAUDIA 08.11 был алерт CABAL_EXPLOSION). Антиспам 120 мин на тип алерта, суточная сводка в 04:00 UTC (09:00 Бишкек), в норме пустой stdout — крон молчит. Доставка: stdout крона (канон), потому что прямой вызов Bot API с токеном из ~/rab9/.env вернул 401 Unauthorized — там токен бота ядра (@rab2610bot), для отчётов не годится; .env не менял. Проверено: 12 офлайн-проверок (`cache/scratch/test_token_watch.py`) — каждый алерт по отдельности, дедуп, сводка раз в сутки, атомарная запись снапшота, тишина при сбое источника, пустой stdout на следующем тике — все PASS (2 первых провала были дефектом теста: порог всплеска объёма считается от среднего часа, а тест подставлял малое значение; защита от ложного срабатывания на первых тиках). E2E через шим на живых данных: цена $0.006846, MC $6.48 млн, ликвидность $680.5 тыс. по 30 парам на 4 DEX, объём 24ч $6.75 млн, саплай 946 214 582, права минта/заморозки отозваны; повторный тик тихий. Файлы: `scripts/token_watch.py`, шим, `PROJECT_MEMORY_GRAPH.md` (новый домен token-watch + маршрут чтения), `data/token_watch_state.json` (в .gitignore). Откат: снять крон `b4b6d759bcb1`, удалить скрипт/шим/снапшот — BURNIE-контур не менялся.
- **18.11.2026 06:50 (Бишкек)** — feat: token_watch — второй токен под наблюдением (CLAUDIA), мультитокенный вотч + крон */15 (SHA-строка ниже)
- **19.11.2026 08:45 (UTC) / 13:45 Бишкек** — fix(ci): красный CI на main — job `gwt / lint-cards` (run 44480622985, коммит b5da475). Диагноз: падение НЕ от b5da475 (тот правил `.ci/check_scenario_map.py`, другой job) — пуш задел `paths:`-фильтр workflow, и линтер снова увидел 92 ошибки в 5 FROZEN-спеках (standalone-analyzer v1.2, analysis-filters v1.1, pumpportal-ingress v0.3, wallet-watch v1.0, accumulation-radar v1.0: 46 сценариев формы OpenSpec `#### Scenario: <имя>` + строки GIVEN/WHEN/THEN без id). Спеки FROZEN не правил (правка замороженной спеки = v-бамп + решение владельца; домены уже внесены в WHITELIST check_scenario_map как намеренно несвязанные — «GWT-binding — на закрытии фичи 2 (T6)»). Правка в `.ci/lint_gwt_cards.py`: prose-форма распознаётся отдельным классом — id не требуется, но полнота GIVEN/WHEN/THEN проверяется (нет шага или шаг пустой → ошибка); жёсткие правила для карточек (`### GIVEN ... `<id>`` + пункты `- WHEN`/`- THEN`) без изменений. Проверено: `check_lint_cases.py` — 10 кейсов (prose полный/без THEN/пустой WHEN/пунктами, карточка без id, карточка с id без пунктов, карточка валидная, невалидный id, `no-ci`-пропуск, спеки репо) — все PASS; прогон по репо: 0 ошибок, 46 предупреждений `unbound prose scenario`, rc=0. Спека и поведение продукта не меняются (правка только CI-тулинга).
- **18.11.2026 01:47** — feat(token-watch): second token (CLAUDIA) under observation — separate multi-token watcher (`b734fc9`)
- **19.11.2026 07:04** — fix(token-watch): honest unknown authorities, no spam on bad state, named digest threshold, drop dead code (`204dbb1`)
- **19.11.2026 07:34** — ci(gwt): whitelist ops runtime files without scenario cards (token_watch, radar_x, kg, loop_state) (`b5da475`)
- **19.11.2026 08:33** — fix(ci): lint-cards recognises OpenSpec prose scenarios (FROZEN specs need no card id) (`eb14688`)
- **19.11.2026 08:35** — chore(ci): actions on Node 24 (checkout@v5, setup-python@v6) (`03c9a01`)
- **19.11.2026 08:54** — fix(ci): close checker findings on lint-cards prose branch (eb14688 RETURN, FAIL) (`d2c4569`)
- **19.11.2026 09:15** — feat(openspec): GWT-биндинг пяти FROZEN-спек (T6) — 42 из 46 prose-сценариев переведены в карточки с id и связаны с pytest-тестами (42 новых теста, 5 файлов) и записями `scenario_map.yaml`; спеки v-бампнуты (форма, не поведение); в CI-набор сценарного job'а добавлены websockets/requests_oauthlib и путь `tests/**`
- **19.11.2026 09:19** — feat(openspec): GWT-binding of five FROZEN domains (T6) — 42 of 46 scenarios bound (`93a579b`)
- **19.11.2026 09:26** — fix(tests): make the new GWT tests CI-safe (repo root, not an absolute path) (`6588eb4`)
- **19.11.2026 09:36** — fix(ci): close the two low notes from the Grok Build review (d2c4569 ACK) (`608df30`)
- **2026-11-19 10:20 UTC** — feat(openspec/T6): закрыты последние 4 prose-сценария. Причина: отсутствовали реальные bindings концентрации top-10, per-token negative social-weight и queue-level confirmed-scam DROP; доставка digest по контракту внешняя. Сделано: чистые operators для concentration/social, пороги 50%/70% и penalty 25%, wiring в verdict и T0_PENDING→QUEUED→ANALYZED→sink, DROP очищает обе очереди и пишет reject; 3 карточки + scenario_map/tests, delivery помечен no-ci без изменения шагов. Проверено: targeted pytest 56 passed; GWT lint 0 errors, 1 expected no-ci skip. Файлы: msf_analysis.py, analyzer_main.py, config.py, operators/operator_analysis_filters.py, operators/__init__.py, две спеки, scenario_map, два GWT-теста. Contract index update: not needed — существующие analysis-filters/operator-layer/signal-state-routing инварианты не изменены.
- **2026-11-19 10:55 UTC — Round 2 (Grok RETURN):** исправлен реальный safety data-flow: `msf_http._extract_baseline` переносит живой Jupiter honeypot-status в enroll/recheck, `t0_tick` и `rate_gate` fail-closed удаляют scam из обеих очередей, а full-analysis DROP теперь пишет `sink(reject)`. Концентрация GMGN трактуется явно как 0..100 (1.0=1%, 61=61%) и добавляется в финальный summary после RugCheck override. Social-weight карточка честно возвращена в prose/open item: production per-token sentiment producer отсутствует; BURNIE-only глобальный snapshot не переиспользован. `operators/__init__.py` добавлен в domain mapping без whitelist. Проверено: 113 pytest passed; GWT lint 0 errors (2 ожидаемых warnings: social prose + delivery no-ci); scenario-map 50 scenarios OK; py_compile/diff-check/secret grep чистые. Файлы: `msf_http.py`, `msf_analysis.py`, `analyzer_main.py`, `operators/`, `config.py`, analysis-filters spec, scenario map, два GWT-теста. Contract index update: not needed — домены и инварианты графа не менялись.
- **19.11.2026 11:09** — fix(analyzer): address Grok RETURN on T6 prose closure (`ea179e5`)
- **19.11.2026 11:23** — feat(analyzer): per-token social-weight producer + bind analysis-filters.social_negative_priority (`178521e`)
- **19.11.2026 11:56** — fix(analyzer): social-weight at rate_gate with zero extra X calls (Grok RETURN) (`a3282cf`)
- **19.11.2026 12:29** — fix(analyzer): hand gate X result to analysis — exactly one X call per token (Grok RETURN r2) (`b6b1714`)
- **19.11.2026 12:51** — test(analyzer): lock social-weight reuse and verdict paths (Grok r3) (`1004be7`)
- **19.11.2026 13:06** — fix(analyzer): no duplicate SOCIAL flag in dedupe recap (Grok r4 LOW) (`ef2c4bd`)
- **19.11.2026 13:40** — chore(openspec): T6 final bookkeeping — 45/46 bound, freeze table rows for v1.3/v1.4 (`eee8c3f`)
- **19.11.2026 13:41** — chore(spec-drift): write back SHA eee8c3f for T6 bookkeeping intent (`8b4a599`)
- **19.11.2026 15:46** — fix(watch): считать цену/ликвидность/объём только по парам SOL/USDC/USDT (`b8f1375`)
- **19.11.2026 15:47** — chore(spec-drift): write back SHA b8f1375 for token_watch pair-selection intent (`dbf80a0`)

- **23.11.2026 03:10–03:20 UTC (09:10–09:20 Бишкек)** — feat(burnie): X-чтение переведено с платного X API на веб-сессию (cookies → внутренний GraphQL x.com). Причина: с 22.11 15:00 UTC X API отдаёт `402 Payment Required · credits depleted` на ВСЕ чтения (профиль, поиск, таймлайн), ключи при этом валидны — прогоны сентимента 22.11 15:00 и 23.11 03:00 пришли без X-данных; владелец 23.11: «да делай 2» (уйти от платного API, чтобы не зависеть от баланса). Сделано: новый модуль `x_web.py` — cookie-сессия (`TWITTER_AUTH_TOKEN`+`TWITTER_CT0` из .env профиля) + публичный веб-bearer, GraphQL только POST (GET отдаёт 404 — замерено), queryId операций резолвятся из бандла `main.<hash>.js` с кэшем 6ч и fallback на замеренные значения; формат ответа = X API v2 (`data`, `includes.users`, `public_metrics`, `referenced_tweets`), поэтому логика трекера не менялась. Транспорт вшит в `burnie_sentiment_tracker.run_xurl` с флагом `X_BACKEND` (по умолчанию `web`, `api` = прежний xurl-путь для откатa). Отличия веб-бэкенда, найденные замерами: оператор `retweets_of:` не работает → переводится в `ACCOUNT filter:nativeretweets`; «кто ретвитнул пост» заменён индексом репостов аккаунта (один поиск на прогон, кэш 5 мин); веб-поиск отдаёт одну страницу ≈20 постов (было до 50). Проверено: живой прогон интерпретатором крона (python3.11) — отчёт полный, `x_api_errors` пуст: фолловеры 27 157, сентимент 14 позитивных / 0 негативных, катализатор @retrover16 (6 171 fol, rt_fresh), драйвер + TA, вердикт СЛЕДИТЬ 73/100; `pytest tests/` 126 passed (+19 новых в `tests/test_x_web.py`), `operators/tests` 30 passed, GWT-lint 0 ошибок/1 ожидаемый warning, scenario-map 51 OK, py_compile чистый. Границы: read-only (X-write запрещён), .env/systemd/cron-расписания/X API-креды не менялись, BURNIE accum-watch и token_watch не тронуты. Откат: `X_BACKEND=api` или `git revert`. Contract index update: `PROJECT_MEMORY_GRAPH.md` — домен burnie-monitoring (+`x_web.py`) и новый маршрут «X-чтение».
- **23.11.2026 03:16** — feat(burnie): X-чтение через веб-сессию (cookies → GraphQL x.com) вместо платного X API (`b1a4f54`)
- **23.11.2026 03:19** — chore(spec-drift): write back SHA b1a4f54 for X-web-read intents (03:10, 03:16) (`13c8967`)
- **23.11.2026 03:20** — chore: CHRONOLOGY auto-append (write-back 13c8967) (`15f6d5b`)
- **24.11.2026 07:25** — feat(radar_x): RADAR_X_BACKEND=off — выключение платного X API флагом (skip, нейтральный social-weight) (`a2e5241`)
- **24.11.2026 07:25** — chore(spec-drift): write back SHA a2e5241 for RADAR_X_BACKEND=off intent (`756073d`)
- **24.11.2026 07:30** — feat(radar_x): единый шлюз транспорта X (off|api|web) + веб-сессия за флагом (off по умолчанию) (`7ca8c0b`)
- **24.11.2026 07:35** — feat(delivery): delivery-reader — digest+alert из sink анализатора в чат (offset, ≤1 сообщение/час) (`a77d67c`)

- **24.11.2026 07:24–07:55 UTC (13:24–13:55 Бишкек)** — шаг 1+2а карточки t_eb994c6a (директива владельца 24.11 «1 да 2 да»): платный X-поиск анализатора выключен, доставка digest+alert в Telegram поднята.
  — Причина: `rab9-analyzer` звал `radar_x.search_x` на каждый токен через `~/rab9/x_oauth.json` (приложение HermesRAB2, платный X API v2) — кабинет 23.11: 174 Read-запроса / 20.05 USD (~0.115 USD/запрос), 24.11 пополнено 5 USD. Доставки в TG не было: sink писал `data/analyses_out/analyses.jsonl` (23.11: 184 verdict / 85 alert / 31 digest), крон-читателя и `delivery_offset.json` не существовало — владелец результатов не видел.
  — Шаг 1 (off): флаг `RADAR_X_BACKEND` (off|api|web) — единственный носитель значения `.env`, доступ через `config.py` (дефолт off при отсутствии/опечатке), потребитель `radar_x.backend()`. При off `search_x` отдаёт нейтральный снимок без сети (ok=False, cacheable=False), `lookup_account` → None, `classify_from_radar` → `no_non_spam_posts` (social-weight нейтральный, пенальти нет, кэш не растёт), анализ не останавливается. Коммиты `a2e5241` (флаг, Junior) + `7ca8c0b` (единый шлюз транспорта off|api|web, дубль off-ветки убран).
  — Шаг 2а (доставка): `scripts/delivery_reader.py` (`a77d67c`) — sink + offset `data/analyses_out/delivery_offset.json` (`last_delivered_id`), в чат только digest+alert, ≤1 сообщение/час, пустое окно = пустой stdout (крон молчит), ротация/пропавший offset = хвост ≤200 записей, окно сообщения ≤20 записей, flock от двойного прогона. Крон профиля rab9 `433a2c592e05` (*/15 * * * *, no_agent, deliver=telegram) + шим `~/.hermes/profiles/rab9/scripts/delivery_reader.py` (единый источник кода — файл в репо).
  — Проверено (шаг 1): процесс с 07:24:17 UTC (PID 677394), `/proc/<pid>/environ` = `RADAR_X_BACKEND=off`; в журнале с 07:24 обращений к api.x.com нет (единственное совпадение «402» — миллисекунды таймстампа `07:24:18,402`); наблюдатель сокетов (20 с × 45 мин, 54 замера) — соединений с IP api.x.com ноль; плотный сэмплер (1 Гц × 330 с, 66 замеров с соединениями) показал, что метод не «слепой»: процесс активно ходит по :443 к Cloudflare/DigitalOcean-сервисам (api.dexscreener.com `2606:4700:4409::6812:268f` ×67, 174.138.15.144, 18.66.122.x), но к api.x.com (162.159.140.229 / 172.66.0.227; AAAA у домена нет — только A, т.е. соединение по IPv6 к нему невозможно) — ни одного попадания; кэш `data/radar_x_per_token.json` 62213 б не менялся с 07:34:42. Рост кэша в 07:34:42 дал НЕ API, а прогон тестов: `tests/test_analysis_filters_gwt.py:547` `put_cached` пишет 200 записей `flood*` в боевой кэш (нет monkeypatch `RADAR_X_CACHE_PATH`) — на отдельную карточку `t_9d4635fe`.
  — Проверено (шаг 2а): крон-тик 07:45:13 UTC → status=ok, сообщение в TG (deliveries.db: delivered, msg 296727304): окно 10 записей, отправлено 3 (1 дайджест + 2 алерта — PENGUIN/KOL_ACTIVATION, Satoshi/CABAL_EXPLOSION). Тесты 175 passed (10 — транспорт radar_x, 9 — delivery-reader); CI-локально: lint-cards 0 ошибок, completeness OK (51 сценарий / 8 файлов).
  — Шаг 2б: код готов и выключен — ветка web (поиск через веб-сессию `x_web.py`, куки, только чтение) с темпом ≤20 поисков/час скользящим окном (`data/radar_x_web_rate.json`, flock) и стопом до ручного снятия при 401/403/429/challenge (`data/radar_x_web_stop.json`); включается после «да» владельца на темп/объём (запрос в шине).
  — Открытый хвост: прод крутит вариант off от Junior (инлайн-проверка env с дефолтом api), в HEAD дефолт off (fail-safe); рестарт `rab9-analyzer` для загрузки HEAD заблокирован гейтом approvals в сессии автора — запрос рестарта отправлен в шину @Hermes.
- **24.11.2026 07:52** — docs(chronology): шаг 1+2а карточки t_eb994c6a — off-флаг X-поиска, delivery-reader, факты проверки (`c6cd944`)
- **24.11.2026 07:52** — chore(spec-drift): write back SHA 7ca8c0b, a77d67c for t_eb994c6a intents (транспорт radar_x + delivery-reader) (`f487367`)
- **24.11.2026 07:59** — docs(chronology): уточнён замер шага 1 t_eb994c6a — api.x.com только A-записи, процесс ходит к Cloudflare-сервисам (`12d386f`)

- **24.11.2026 08:05–08:15 UTC (13:05–13:15 Бишкек)** — фикс карточки t_9d4635fe: прогон тестов больше не пишет в боевой кэш анализатора.
  — Причина: `tests/test_analysis_filters_gwt.py::test_social_deferred_repicks_queue_radar_after_ttl` (стр. 547) звал `put_cached` в цикле на 200 записей без подмены `RADAR_X_CACHE_PATH` — каждый `pytest tests/` перезаписывал боевой `data/radar_x_per_token.json` 200 синтетическими записями `flood*` с будущим `ts` (15.01.2027 15:00) и вытеснял реальные (prune по `max_entries`); файл испорчен ещё прогоном 07:34:42 UTC. Дополнительно найдена вторая течь (шаг 2 карточки): `msf_analysis.build_compact_analysis_text` → `dedupe_record` писал в боевой `data/msf_dedupe.json` из тестов, которые мокали только `check_dedupe` (ветку чтения).
  — Что сделал (только тесты): новый `tests/conftest.py` с autouse-фикстурой `_isolate_prod_state` — `RADAR_X_CACHE_PATH` (env) и `msf_dedupe.DEDUPE_PATH` (модульная константа) уводятся в `tmp_path` на каждый тест, ни один тест не может писать в боевой `data/`; в самом тесте добавлена явная подмена `_radar_cache_path(...)`; `tests/conftest.py` внесён в whitelist `.ci/check_scenario_map.py`. Боевой код, `operators/`, `.env`, systemd, cron и `RADAR_X_BACKEND` (остаётся off) не тронуты.
  — Как проверил (до/после): сентинел-проба — до фикса одиночный тест затирал подложенный файл (md5 `19856c18…` → `099438a8…`), после фикса сентинел выживает побайтово; полный прогон `pytest tests/ operators/tests` = **175 passed**; `md5sum data/radar_x_per_token.json` до и после идентичен (`099438a8a345659f0e1c48aed4205223`), mtime не меняется; снимок 549 файлов `data/` до/после — 0 изменений; плагин-наблюдатель по `data/`, `loop_state.json`, `knowledge_graph/` не зафиксировал ни одной записи из тестов. CI-локально: lint-cards 0 ошибок/1 warning (13 файлов, 51 сценарий), completeness 51 сценарий OK, affected-сценарии 12 passed.
  — Восстановление боевого кэша невозможно: реальные записи вытеснены прогоном 07:34:42 UTC; после фикса файл стабилен (проверено прогонами).
  — Файлы: `tests/conftest.py` (новый), `tests/test_analysis_filters_gwt.py`, `.ci/check_scenario_map.py`, `spec_drift_log.md`.
  — Contract index update: not needed (домен/инварианты не менялись — правка изолирует тесты от прод-состояния).
- **24.11.2026 08:10** — test(analysis-filters): изолировать прод-состояние от тестов (radar_x + msf_dedupe) [t_9d4635fe] (`33a274b`)
- **24.11.2026 08:10** — chore(spec-drift): write back SHA 33a274b for t_9d4635fe intent + CHRONOLOGY хвост (`9b4418c`)

- **24.11.2026 09:06–09:12 UTC** — fix(delivery): отчёт delivery-reader приведён в человеческий вид (прямое указание владельца 24.11: «приведи отчёт в порядок»). Было: служебная шапка «В очереди: 20 записей (дайджестов: 0, алертов: 2); вердиктов/отказов без отдельного сообщения: 18» и англоязычные строки кабала («Фаза: CABAL_EXPLOSION | Риск: high», «3+ pairs in 24h (11 total, 3 DEXes)», «Volume > MC: 9.7x (pump in progress)»), без вердикта и без ссылки на пул. Стало: русский отчёт — окно данных и время отправки, расшифрованный счёт проверенных записей, нумерованные алерты, фаза и риск по-русски, сигналы кабала переведены и расшифрованы, ссылка на пул DexScreener, по каждому алерту вердикт (CABAL_EXPLOSION → НЕ СЛЕДИТЬ, KOL_ACTIVATION/PUMPFUN_WHALE_AIRDROP → НАБЛЮДАТЬ), сводка окна расшифрована (оценка/отказ/алерт) со списком токенов окна. Переписывание сделано в delivery-слое (`scripts/delivery_reader.py`) — анализатор (msf_http/cabal_detector/analyzer_main) не тронут, иначе потребовался бы рестарт rab9-analyzer, который ждёт решения владельца; незнакомая форма записи отдаётся как есть (данные не теряются). Проверено: живой прогон через шим крона (интерпретатор Hermes, `--dry-run`, реальный sink) — 3 алерта и сводка отрендерены по-русски; `pytest tests/` 151 passed (+6 новых тестов формата), operators/tests 30 passed, GWT-lint 0 ошибок/1 warning, scenario-map 51 OK. Границы: контракт доставки (offset, интервал «не чаще раза в час», тишина на пустом окне) и sink-формат не менялись.
- **24.11.2026 09:08** — fix(delivery): отчёт анализатора — по-русски, с расшифровкой и вердиктом (`25dd384`)
- **24.11.2026 09:09** — chore(spec-drift): write back SHA 25dd384 for delivery-report intent + CHRONOLOGY auto-append (`e9091ea`)

- **24.11.2026 13:55–14:20 UTC** — feat(delivery): в чат идут только токены с потенциалом роста (прямое указание владельца: «не нужно присылать бесперспективные токены, присылай только нужные»). Уточнения владельца тем же чатом: порог — MC ≥ $5 млн; ложные срабатывания по известным токенам гасить стоп-листом **в детекторе**. Что сделано: (1) `scripts/delivery_reader.py` строит сообщение только из verdict-записей, прошедших фильтр «потенциал роста» — капа ≥ $5 млн, оценка ≥ 85/125, ончейн-риск 🟢, умные деньги набирают позицию, топ-10 ≤ 30%, нет кабал-алерта за сутки по адресу; кабал-алерты и сводка окна больше не повод для сообщения (раньше именно они и приходили); карточка токена по-русски: капа расшифрована ($161,5 млн), признаки роста, покупки/продажи, совет анализатора, ссылка на пул, вердикт СЛЕДИТЬ. (2) `cabal_detector.py` — стоп-лист `KNOWN_MAJOR_MINTS` (wSOL, USDC, USDT, mSOL, JitoSOL; адреса сверены по DexScreener 24.11) срабатывает до запроса пар: 24.11 детектор дважды выдал «КАБАЛ: USD Coin ($USDC)» по настоящему USDC (30 пар, 5 DEX). Границы: контракт доставки (offset, «не чаще раза в час», ротация, тишина на пустом окне) и sink-формат не менялись; пороги скоринга, спеки FROZEN, systemd и .env не трогались. Замер на реальном sink 24.11: за окно 49 оценок, ни одна не прошла фильтр — три токена выше порога капы (GOTF $161,5 млн, UOF $16,6 млн, UGOS $154,9 млн) анализатор сам пометил AVOID (RugCheck HIGH RISK, у двух по 7 держателей, топ-10 99–100%), остальные — микрокапы $6–184 тыс. Проверено: `pytest tests/` 154 passed, operators/tests 30 passed, GWT-lint 0 ошибок, scenario-map 51 OK, живой прогон через шим крона. **Стоп-лист в детекторе вступит в силу только после рестарта `rab9-analyzer`, который ждёт решения владельца** (вместе с ним развернётся остальной HEAD).
- **24.11.2026 13:58** — feat(delivery): слать только токены с потенциалом роста (владелец 24.11) (`f48f55f`)
- **24.11.2026 13:59** — chore(spec-drift): write back SHA f48f55f + CHRONOLOGY auto-append (`7095605`)

- **24.11.2026 14:40 UTC** — Порог капы фильтра «потенциал роста» опущен владельцем: $5 млн → **$500 тыс.** (`MC_MIN_USD` в `scripts/delivery_reader.py`). Остальные гейты не тронуты (оценка ≥85/125, ончейн-риск 🟢, «Умные деньги: набор», топ-10 ≤30%, без кабал-алерта за сутки). Замер на реальных записях того же дня: при $500 тыс. за сутки **по-прежнему 0 прошедших**, потому что капа не узкое место — токенов ≥$500 тыс. за сутки всего четыре (GOTF $161,5 млн 75/125, UOF $16,6 млн 71/125, UGOS $154,9 млн 71/125, «?» $69 млрд 50/125) и все четыре блокируются качеством: AVOID по RugCheck (высокий риск/ловушка), низкая оценка, отсутствие набора умных денег. Узкое место — требование «умные деньги набирают позицию»: за сутки набор зафиксирован всего у 5 токенов (PEPE, FoolCoin, DUVAL, nip, Unemployed), и все они не проходят по оценке/риску или помечены кабалом. Проверено: `pytest tests/test_delivery_reader.py` 18 passed, живой прогон через шим крона: «оценок 50, ни одна не прошла фильтр».
- **24.11.2026 14:04** — feat(delivery): порог капы фильтра опущен до $500 тыс. (владелец 24.11) (`3da5bda`)
- **24.11.2026 14:04** — chore(spec-drift): write back SHA 3da5bda + CHRONOLOGY auto-append (`e23e25b`)
- **24.11.2026 14:19** — chore: CHRONOLOGY auto-append (лог коммитов) (`7e84bf3`)

- **24.11.2026 14:20 UTC** — Рестарт `rab9-analyzer.service` по прямому указанию владельца («рестартни») — чтобы вступил в силу стоп-лист известных минтов из `cabal_detector.py` (коммит `f48f55f`). Сервис поднялся: PID 2419926, `active`, старт 14:20:05 UTC, порт :8089 слушает новый PID, журнал чистый (0 ошибок/трейсбэков), ингресс жив (`POST /msf-signal` 200), sink пишется. Подхвачен HEAD main: mtime `cabal_detector.py` 13:57 < старт процесса 14:20, на диске `analyze(USDC)` → `skipped=known_major_mint`, `phase=clean`, `patterns=[]`. Перед рестартом бэкап `loop_state.json` + `analyses.jsonl` + `delivery_offset.json` (cache/scratch/pre-restart-20261124-141953). План отката: `git checkout 25dd384 -- cabal_detector.py` + рестарт. Контур доставки (гейт качества, порог $500 тыс.) живёт в cron-слое и рестарта не требовал. Гейтвей и `rab9-crypto-hermes` не трогались.
- **24.11.2026 14:22** — chore(chronology): рестарт rab9-analyzer 24.11 (включение стоп-листа минтов) (`bc3a4db`)

- **24.11.2026 14:40 UTC** — Решение владельца через fleet-шину (agent-bus, abe3b374): **гейты фильтра доставки не трогать 3 суток**, 27.11 — сводка «сколько токенов прошло/отсеяно и каким гейтом» (особенно «умные деньги: набор»); если прошедших 0 — заготовка варианта «набор = бонус к оценке, не обязательный», без внедрения до «да» владельца. Под это сделан read-only инструмент `scripts/gate_report.py` (+ `tests/test_gate_report.py`, 10 тестов): читает sink анализатора вместе с ротированными `analyses.*.jsonl`, применяет ТЕКУЩИЕ гейты из `scripts/delivery_reader.py` (своей копии порогов нет) и считает по окну: оценки, прошедшие, задетые каждым гейтом, отсеянные только этим гейтом и вариант «SM = бонус». Скрипт ничего не пишет и offset не двигает. Предварительный замер (окно 21.11 14:38 – 24.11 14:38 UTC, 72 ч, 573 оценки): прошло 2, отсеяно 571; узкое место — не капа: «умные деньги не набирают» задето у 496 токенов (только им отсеяно 7), капа <$500 тыс. — 469 (только капой 25), оценка <85 — 382, ончейн-риск 🔴 — 214, AVOID — 195, топ-10 >30% — 148, кабал-алерт — 60. Вариант «набор бонусом» дал бы 9 вместо 2. Живой контур: с 14:00 UTC крон 433a2c592e05 молчит (14:00/14:15/14:30 — silent), последняя доставка 13:45 (старая форма). Проверено: `pytest tests/` 165 passed, operators/tests 30 passed, GWT-lint 0 ошибок, scenario-map OK (`--base HEAD~1`). Крон-задание на сводку 27.11 заведено в профиле rab9. Гейты, пороги, sink-формат, offset, analyzer/cabal_detector, .env, systemd не трогались.
- **24.11.2026 14:40** — feat(ops): gate-report — read-only сводка гейтов фильтра доставки (решение владельца 24.11) (`dcdc5a3`)
- **24.11.2026 14:41** — chore(spec-drift): write back SHA dcdc5a3 + правка времени записи CHRONOLOGY (`ceb796c`)
- **24.11.2026 14:41** — chore: CHRONOLOGY auto-append (лог коммитов) (`79e6f14`)
- **02.12.2026 01:17** — watch: закрыт класс опоздавших алертов (4 контура, «делай все 4») (`0b28a20`)
- **02.12.2026 01:18** — chore(spec-drift): write back SHA 0b28a20 (`47dcf86`)
- **02.12.2026 23:27** — watch: GROKSIE снят с наблюдения (указание владельца) (`79e9f95`)
- **02.12.2026 23:27** — chore(spec-drift): write back SHA 79e9f95 (`f2315b1`)
- **03.12.2026 00:58** — dex-вотч: антискам в отборе новых пулов (кейс EXEN) (`ff295eb`)
- **03.12.2026 00:58** — chore(spec-drift): write back SHA ff295eb (`40d71e5`)
- **03.12.2026 01:41** — JOB (DogWifJob) взят под наблюдение + DEX-сводка по движению (`382b843`)
- **03.12.2026 01:41** — JOB (DogWifJob) взят под наблюдение + DEX-сводка по движению (`60c9938`)
- **03.12.2026 01:42** — chore(spec-drift): write back SHA 60c9938 (`6661a12`)
- **03.12.2026 02:21** — feat(signals): ловим начало разгона, а не откат — запал, тихий набор, аномалия + KOL-вотч (`481fa5a`)
- **03.12.2026 02:21** — spec(drift): SHA 481fa5a в строке интента 02:16 (`609684c`)
- **03.12.2026 02:21** — chore(chronology): индекс коммитов 02:21 (`b45f270`)
- **03.12.2026 02:26** — fix(signals): порог объёма $2000 — мёртвые токены больше не шумят (`33e0847`)
- **03.12.2026 02:26** — chore(spec-drift): SHA 33e0847 (`31434df`)
- **03.12.2026 02:27** — chore(chronology): индекс коммитов 02:27 (`7819e93`)
- **03.12.2026 03:51** — feat(dex): потолок капитализации $3 млн в витринах (`0ce57b9`)
- **03.12.2026 03:51** — chore(spec-drift): SHA 0ce57b9 (`e8cb213`)
- **03.12.2026 04:02** — fix(dex): кулдаун больше не съедает находки (`6aa6c75`)
- **03.12.2026 04:02** — chore(spec-drift): SHA 6aa6c75 (`0437dce`)
- **03.12.2026 04:31** — fix(dex): допуск 60 с к кулдауну — крон не стартует секунда-в-секунду (`8bde62e`)
- **03.12.2026 04:32** — chore(spec-drift): SHA 8bde62e (`75c9afd`)
- **03.12.2026 04:43** — feat(watch): MARS взят в наблюдение + честный возраст токена (`cb9f8c2`)
- **03.12.2026 04:43** — chore(spec-drift): SHA cb9f8c2 (`833b767`)
- **03.12.2026 04:43** — docs(chronology): MARS в наблюдении + порог истории 6 ч (`6d34fea`)
- **03.12.2026 05:55** — fix(watch): честный период сравнения у молодого токена (`c1a8235`)
- **03.12.2026 05:56** — chore(spec-drift): SHA c1a8235 (`1a89c7b`)
- **03.12.2026 05:56** — docs(chronology): честный период сравнения у молодого токена (`0b4cb3d`)
