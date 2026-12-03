#!/usr/bin/env python3
"""Наблюдение за токенами второго контура (не BURNIE) — мультитокенный вотч.

Зачем: 18.11.2026 владелец (Сергей) попросил взять под наблюдение второй токен
(CLAUDIA, mint 2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM). BURNIE-скрипты
заточены под один минт, поэтому здесь ОТДЕЛЬНЫЙ контур: BURNIE-pipeline
(sentiment, accum-watch, price-watch) не читается и не меняется.

Что делает за один тик (крон, no_agent, тишина в норме):
  1) DexScreener: цена = МЕДИАНА по парам, котируемым в SOL/USDC/USDT; ликвидность
     и объём — сумма по этим же парам, число пар и DEX-ов, изменения 5м/1ч/6ч/24ч,
     покупки/продажи 24ч. Пары с экзотической котировкой в расчёт НЕ входят: их
     USD-оценку DexScreener иногда считает битой (19.11 meteora CLAUDIA/MM отдала
     priceUsd $61.15 и «ликвидность» $9.98 млн при реальных $0.0064 и ~$1 тыс. —
     ошибка ~×9600 в курсе MM, из-за неё ложный «+829 807%» и MC $58 млрд).
     Такие пары выносятся отдельной строкой и один раз сообщаются владельцу.
  2) Solana RPC (публичный, без ключей): живой саплай (getTokenSupply) и один раз
     — права mint/freeze (safety-строка).
  3) Алерты (каждый — только при срабатывании порога):
       • РЕЗКОЕ ДВИЖЕНИЕ ЦЕНЫ  — ±15% за ≤1ч или ±50% за 24ч
       • СЛИВ ЛИКВИДНОСТИ      — ≥15% за сутки (от значения сутки назад или от пика)
       • ВСПЛЕСК ОБЪЁМА        — объём за 1ч ≥ 5× среднего часового за сутки
       • ПЕРЕВЕС ПРОДАЖ        — покупок/продаж 24ч < 0.5 при объёме ≥ $500 тыс.
       • ИЗМЕНЕНИЕ САПЛАЯ      — ±0.5% (сжигание печью / докомпаунд минта)
       • РАЗМНОЖЕНИЕ ПАР       — +3 пары и больше за сутки (в пайплайне RAB9 это
                                 признак кабала: 08.11 по CLAUDIA был CABAL_EXPLOSION)
       • ПАРА ВНЕ РАСЧЁТА     — один раз на адрес пары: экзотическая котировка
                                 с «ликвидностью» ≥ 5× от чистых пар (спуф-витрина)
  3b) СИГНАЛЫ РАЗГОНА (VOLUME_WATCH, 02.12.2026; перекалибровка 03.12.2026):
     для наблюдаемых токенов (CLAUDIA, BURNIE, JOB) — 5-минутные свечи
     GeckoTerminal по главному пулу, только по ЗАКРЫТЫМ свечам. Три сигнала:
       • ЗАПАЛ        — объём свечи ≥ max(3× медианы суток, 0,7× p95 суток) И
                        свеча ≥ +2,5%: первый импульс. На истории JOB (13,3 дня,
                        7 разгонов ≥+20%/час) накрыл 7 из 7, медиана хода +8,9%
                        за 2 ч, но медианная просадка −6,4% — это «смотреть», не вход.
       • ТИХИЙ НАБОР  — рост ≥8% за 30 мин при объёме 0,8–2,5× медианы суток:
                        рост без вспышки. 02.12 у JOB шёл 30 мин до запала
                        (+26,1% с 19:30 до 20:05 на объёме ниже медианы).
       • АНОМАЛИЯ     — объём ≥20× медианы суток при любом движении цены.
                        Прежнее правило требовало плоской цены (|Δ|≤10%) и на
                        истории JOB дало 6 срабатываний, ни одно не дало +15%:
                        оно ловило разгрузку после движения, а не начало.
     Причина: цена — самый поздний индикатор. 01.12 CLAUDIA сделала +178% внутри
     одного 5-мин окна между тиками 18:08 и 18:23, а объём был ×21 к медиане уже
     в 18:05 при цене +6% — этот сигнал и ловим. Тик контура — раз в 5 минут.
     Санити-гейт (19.11): скачок цены больше ×10 между тиками — аномалия источника,
     а не рынок: алерт не отправляем, а тики с битой оценкой вычищаем из истории,
     иначе следующие 24 ч сыпались бы ложные «падение цены» и «слив ликвидности».
  4) Раз в сутки (04:00 UTC = 09:00 Бишкек) — короткая сводка по всем токенам.
Повтор одного и того же типа алерта — не чаще 120 мин (антиспам).
Время в сообщениях — Бишкек (UTC+5), как у владельца.

Запуск: python3 scripts/token_watch.py            (крон — тот же файл через шим)
Данные: data/token_watch_state.json
Доставка: печать в stdout → крон (no_agent) отдаёт текст в Telegram-чат профиля.
Ничего не печатается в норме (тишина), сообщения — только при событии.
ВАЖНО: 18.11 прямой вызов Telegram API с токеном из ~/rab9/.env дал 401 —
у проекта токен бота ядра (@rab2610bot), для отчётов он не годится; канонный
путь доставки — stdout + deliver=telegram у крона (как у BURNIE-контура).
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAB9_DIR = Path("/home/hermes-workspace/rab9")
STATE_PATH = RAB9_DIR / "data" / "token_watch_state.json"

# ── что наблюдаем ────────────────────────────────────────────────────────────
TOKENS = [
    {
        "symbol": "CLAUDIA",
        "mint": "2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM",
        "note": "мем про поп-звезду (claudia.gallery, X @SolClaudia_), ~6 недель от роду",
        "history": "17.10 в пайплайне RAB9: 98/125 «ХОРОШИЙ» — 8880 холдеров, топ-10 16%, "
                   "права mint/freeze отозваны; 08.11: алерт CABAL_EXPLOSION (30 пар, "
                   "предпочтение Meteora)",
    },
    {
        "symbol": "JOB",
        "mint": "9Pq7aLAbhDG2tTnS22cm6kuysZVcZpLFE368HWuypump",
        "note": "DogWifJob (dogwifjob.com, X @dogwifjob_sol, TG @dogwifjob), ~36 дней от роду",
        "history": "03.12 (по указанию владельца): RugCheck 1/100 — права mint/freeze отозваны, "
                   "топ-10 9,0%, 8 631 холдер, ликвидность $287 тыс., объём 24ч $1,66 млн, "
                   "капитализация $6,1 млн; на CoinGecko (dogwifjob). Взят в наблюдение после "
                   "двух дневных рывков: 01.12 +85%, 02.12 +84% (0,0018 → 0,0063)",
    },
    {
        "symbol": "MARS",
        "mint": "DunRxusqQj6xrqyaTEQ55hPVNPxpzYVobpGU5JFYpump",
        "note": "MarsCoin (marscoinmeme.site, X @MarsCoinMemeSOL), запуск 03.12 ~04:00 UTC",
        "history": "03.12 (по указанию владельца «mars»): 45 минут от роду, капитализация $712 тыс., "
                   "ликвидность $62,9 тыс. (LP 100% залочен, pump AMM), объём $1,71 млн, "
                   "27 840 сделок (17 028 покупок / 10 812 продаж), 4 644 холдера, топ-10 17,8% "
                   "(шесть кошельков по ~1,8% — равномерная раздача, похоже на пачку ранних), "
                   "создатель с нулевым балансом, RugCheck 1/100 — права mint/freeze отозваны, "
                   "инсайдерских сетей не найдено. Токен молодой: наблюдать, не входить",
    },
]

# ── пороги и тайминги ────────────────────────────────────────────────────────
PRICE_FAST_PCT = 15.0      # движение за ≤1ч
PRICE_DAY_PCT = 50.0       # движение за 24ч
LIQ_DROP_PCT = 15.0        # слив ликвидности за сутки
VOL_SPIKE_X = 5.0          # объём за час против среднего часового
MIN_HISTORY_H = 6.0        # моложе — «средний час за сутки» ещё не статистика
SELL_RATIO = 0.5           # покупок/продаж за сутки ниже — продажи доминируют
SELL_MIN_VOL = 500_000.0   # ...но сообщаем только при таком объёме за сутки
SUPPLY_CHANGE_PCT = 0.5    # сжигание/допечатка саплая
NEW_PAIRS_24H = 3          # рост числа пар за сутки
ALERT_COOLDOWN_MIN = 120   # антиспам на тип алерта
METRIC_VERSION = 2         # v2 (19.11): цена/ликвидность/объём — только по парам SOL/USDC/USDT
CLEAN_QUOTES = frozenset({"SOL", "USDC", "USDT"})  # котировки, которым верим в USD
SANITY_JUMP_X = 10.0       # расхождение цены/ликвидности больше — битая запись пары
PRICE_SPREAD_X = 3.0       # цена пары дальше этого от медианы — запись не берём
EXOTIC_LIQ_X = 5.0         # экзотическая пара крупнее чистых в столько раз — сообщаем
DIGEST_UTC_HOUR = 4        # 04:00 UTC = 09:00 Бишкек
DIGEST_TREND_PCT = 15.0    # заметное суточное движение для вердикта
BISHKEK = timezone(timedelta(hours=5))
DEX_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) RAB9/1.0"}
RPC_URL = "https://api.mainnet-beta.solana.com"

# ── ранний сигнал по объёму (3b, 02.12.2026) ─────────────────────────────────
VOLUME_WATCH = [
    {"symbol": "CLAUDIA", "mint": "2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM"},
    {"symbol": "BURNIE", "mint": "CGEDT9QZDvvH5GmVkWJH2BXiMJqMJySC9ihWyr7Spump"},
    {"symbol": "JOB", "mint": "9Pq7aLAbhDG2tTnS22cm6kuysZVcZpLFE368HWuypump"},
    {"symbol": "MARS", "mint": "DunRxusqQj6xrqyaTEQ55hPVNPxpzYVobpGU5JFYpump"},
]
GT_OHLCV_5M = ("https://api.geckoterminal.com/api/v2/networks/solana/pools/"
               "%s/ohlcv/minute?limit=300&aggregate=5")
# Последние сделки пула — до 300 записей. Нужны для детектора накрутки объёма.
GT_TRADES = "https://api.geckoterminal.com/api/v2/networks/solana/pools/%s/trades"
GT_MIN_GAP_S = 2.5            # пауза между запросами к GeckoTerminal (лимит витрины)
GT_429_PAUSE_S = 8.0          # пауза перед повтором после 429
_GT_LAST = [0.0]              # время последнего запроса к GeckoTerminal
# Запал: объём резко выше обычного И цена уже пошла. Порог = max(VOL_IGNITE_X ×
# медианы, VOL_IGNITE_P95_K × p95) — калибровка по самому токену: у ликвидного
# CLAUDIA медиана шумит сильнее, поэтому абсолютный ×3 там давал бы вдвое больше
# ложных срабатываний (проверено на 2998 свечах 22.11–03.12).
VOL_IGNITE_X = 3.0            # минимум: во столько раз объём выше медианы суток
VOL_IGNITE_P95_K = 0.7        # и не ниже 0,7 × p95 объёмов суток
VOL_IGNITE_PCT = 2.5          # рост закрытой свечи, % — ниже считаем шумом
VOL_IGNITE_COOLDOWN_MIN = 45  # антиспам на токен

# Тихий набор: рост без вспышки объёма — самый ранний признак набора позиции.
VOL_QUIET_PCT = 8.0           # рост за 30 минут, %
VOL_QUIET_MIN_X = 0.8         # объём 30 минут от медианы: ниже — мёртвый рынок
VOL_QUIET_MAX_X = 2.5         # выше — это уже запал, а не тихий набор
VOL_QUIET_COOLDOWN_MIN = 180

# Аномалия объёма: всплеск при любом движении цены (в т.ч. слив).
# Порог 20× и кулдаун 240 мин — по истории: при 10×/60 мин на CLAUDIA выходило
# 43 срабатывания за 10 дней (спам); 20×/240 мин даёт 1,3/сутки у CLAUDIA
# и 0,2/сутки у JOB при сохранении самых крупных всплесков.
VOL_ANOMALY_X = 20.0
VOL_ANOMALY_COOLDOWN_MIN = 240

VOL_ALERTS_MAX_PER_RUN = 3    # не больше трёх сигналов разгона за тик
# Абсолютный пол объёма: у мёртвого токена «×20 к медиане» — это $90 против $4,5
# (BURNIE 03.12 02:00 присылал именно такое). Сигнал обязан быть заметен в деньгах.
VOL_MIN_USD = 2_000.0         # минимум объёма на сигнал (5 мин; для тихого набора — 30 мин)
VOL_LOOKBACK = 288            # сутки 5-мин свечей
VOL_MIN_CANDLES = 12          # меньше — статистики нет, молчим
SNAPSHOT_KEEP = 600           # ~50 ч истории при тике раз в 5 мин

# ── бот-ферма: накрутка объёма (03.12.2026, разбор MARS) ─────────────────────
# MARS: 300 сделок за 70 с одними и теми же 76 кошельками, 98% сделок дешевле
# $1, боты держат 0 токенов. Пороги — по этому замеру с запасом вниз.
FARM_MIN_TRADES = 100         # меньше сделок в срезе — статистики нет
FARM_MIN_TPS = 1.0            # сделок в секунду: живая розница столько не даёт
FARM_TX_RATE_GATE = 0.8       # темп по DexScreener, ниже — GeckoTerminal не дёргаем
FARM_DUST_PCT = 60.0          # доля сделок дешевле $1
FARM_OVERLAP_PCT = 50.0       # повторяемость кошельков от прошлого тика
FARM_WALLET_TTL_MIN = 60      # «свои» кошельки помним час: окно сделок короче тика
FARM_COOLDOWN_MIN = 720       # 12 ч на токен
FARM_WALLETS_KEEP = 200       # сколько адресов помним для сравнения


# ── окружение и доставка ─────────────────────────────────────────────────────
def now_bk() -> datetime:
    return datetime.now(timezone.utc).astimezone(BISHKEK)


# ── источники данных ─────────────────────────────────────────────────────────
def _get_json(url, timeout=20):
    req = urllib.request.Request(url, headers=DEX_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _gt_json(url, timeout=20):
    """Запрос к GeckoTerminal с паузой между вызовами.

    У витрины жёсткий лимит: серия из 4–5 запросов подряд уже даёт 429 (проверено
    03.12: 08:20 и 08:25 — четвёртый токен оставался без свечей). Держим паузу
    GT_MIN_GAP_S между запросами и один раз повторяем после 429.
    """
    gap = GT_MIN_GAP_S - (time.time() - _GT_LAST[0])
    if gap > 0:
        time.sleep(gap)
    try:
        for attempt in range(2):
            try:
                return _get_json(url, timeout)
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempt == 0:
                    time.sleep(GT_429_PAUSE_S)
                    continue
                raise
    finally:
        _GT_LAST[0] = time.time()
    return {}


def rpc(method, params, attempts=4):
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                          "params": params}).encode()
    for i in range(attempts):
        try:
            req = urllib.request.Request(RPC_URL, data=payload,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if "result" in data:
                return data["result"]
        except Exception:  # noqa: BLE001 — 429/таймауты публичного RPC
            time.sleep(1.5 * (i + 1))
    return None


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _median(values) -> float:
    vals = sorted(v for v in values if v > 0)
    if not vals:
        return 0.0
    n = len(vals)
    mid = n // 2
    return vals[mid] if n % 2 else (vals[mid - 1] + vals[mid]) / 2.0


def _quote(p: dict) -> str:
    return str(((p.get("quoteToken") or {}).get("symbol")) or "").strip().upper()


def _liq_of(p: dict) -> float:
    return _f((p.get("liquidity") or {}).get("usd"))


def split_pairs(pairs):
    """Чистые пары (котировка SOL/USDC/USDT) и прочие — с экзотической котировкой."""
    valid = [p for p in pairs if isinstance(p, dict)]
    clean = [p for p in valid if _quote(p) in CLEAN_QUOTES]
    exotic = [p for p in valid if _quote(p) not in CLEAN_QUOTES]
    return clean, exotic


def pick_pair(pairs):
    """Глубочайшая ДОСТОВЕРНАЯ пара: чистая котировка + цена рядом с медианой.

    Битая USD-запись пары отбрасывается по расхождению с медианой, а не по
    ликвидности: 19.11 meteora CLAUDIA/MM отдала priceUsd $61.15 (ошибка ~×9600
    в курсе MM) при «ликвидности» $9.98 млн — по ликвидности она «побеждала».
    """
    clean, _ = split_pairs(pairs)
    pool = clean or [p for p in pairs if isinstance(p, dict)]
    if not pool:
        return None
    med = _median([_f(p.get("priceUsd")) for p in pool])
    if med:
        ok = [p for p in pool
              if _f(p.get("priceUsd")) > 0
              and max(_f(p.get("priceUsd")), med) / min(_f(p.get("priceUsd")), med) <= PRICE_SPREAD_X]
        if ok:
            pool = ok
    return max(pool, key=_liq_of)


def fetch_dex(mint: str) -> dict:
    """Сводка по токену: цена, ликвидность/объём, сделки, пары.

    Цена — медиана по парам с котировкой SOL/USDC/USDT; ликвидность и объём —
    суммы по ним же. Экзотические пары в расчёт не входят (см. пояснение в шапке).
    """
    out: dict = {"ok": False}
    try:
        data = _get_json("https://api.dexscreener.com/latest/dex/tokens/%s" % mint)
        pairs = [p for p in (data.get("pairs") or []) if isinstance(p, dict)]
        if not pairs:
            return out
        clean, exotic = split_pairs(pairs)
        best = pick_pair(pairs)
        if best is None:
            return out
        base = clean or pairs          # нет ни одной чистой пары — считаем по всем (как раньше)
        base = sorted(base, key=_liq_of, reverse=True)
        price = _median([_f(p.get("priceUsd")) for p in base]) or _f(best.get("priceUsd"))
        best_price = _f(best.get("priceUsd"))
        best_mc = _f(best.get("marketCap"))
        implied_supply = (best_mc / best_price) if best_price else 0.0
        txns = (best.get("txns") or {}).get("h24") or {}
        buys, sells = txns.get("buys"), txns.get("sells")
        ratio = round(_f(buys) / _f(sells), 2) if _f(sells) > 0 else None
        # сделки за 5 минут — дешёвый предфильтр для детектора бот-фермы:
        # GeckoTerminal (сделки поштучно) дёргаем только если темп уже подозрительный
        tx5m = (best.get("txns") or {}).get("m5") or {}
        tx5 = _f(tx5m.get("buys")) + _f(tx5m.get("sells"))
        exotic_sorted = sorted(exotic, key=_liq_of, reverse=True)
        top = exotic_sorted[0] if exotic_sorted else None
        out.update({
            "ok": True,
            "price": price or None,
            # MC считаем по той же цене, что показываем: иначе цифры расходятся
            "mc": round(price * implied_supply) if (price and implied_supply) else (best_mc or None),
            "liq": sum(_liq_of(p) for p in base),
            "vol24": sum(_f((p.get("volume") or {}).get("h24")) for p in base),
            "vol1h": sum(_f((p.get("volume") or {}).get("h1")) for p in base),
            # возраст главных пар: у молодого токена «средний час за сутки» считается
            # по первым минутам и даёт фиктивные всплески (MARS 03.12: ×24 на 45-й минуте)
            "created_ms": min([_f(p.get("pairCreatedAt")) for p in base
                               if p.get("pairCreatedAt")] or [0]),
            "chg_1h": _f((best.get("priceChange") or {}).get("h1")),
            "chg_24h": _f((best.get("priceChange") or {}).get("h24")),
            "buys": buys, "sells": sells, "ratio": ratio,
            "tx5": tx5,
            "pairs": len(pairs),
            "clean_pairs": len(base),
            "exotic_pairs": len(exotic),
            "exotic_liq": sum(_liq_of(p) for p in exotic),
            "exotic_top": ({
                "pair": top.get("pairAddress") or "",
                "dex": top.get("dexId") or "?",
                "quote": _quote(top) or "?",
                "role": ("base" if str(((top.get("baseToken") or {}).get("address")) or "") == mint else "quote"),
                "price": _f(top.get("priceUsd")),
                "liq": _liq_of(top),
                "vol24": _f((top.get("volume") or {}).get("h24")),
                "url": top.get("url") or "",
            } if top else None),
            "dexes": len({p.get("dexId") for p in pairs}),
            "pool_url": best.get("url") or (base[0].get("url") if base else None),
            # адрес главного пула нужен контуру раннего сигнала по объёму (GeckoTerminal)
            "pool_address": best.get("pairAddress") or "",
        })
    except Exception:  # noqa: BLE001 — DexScreener недоступен: тишина, не спамим
        pass
    return out


def _age_h(dex: dict) -> float | None:
    """Возраст главных пар пула в часах (None — биржа не сказала)."""
    created_ms = _f(dex.get("created_ms"))
    if not created_ms:
        return None
    return ((time.time() * 1000.0) - created_ms) / 3_600_000.0


def fetch_supply(mint: str):
    res = rpc("getTokenSupply", [mint])
    if not res:
        return None
    val = _f((res.get("value") or {}).get("uiAmountString"))
    return val or None


def fetch_authorities(mint: str) -> dict:
    """Один раз на токен: отозваны ли права минта/заморозки (safety-строка)."""
    res = rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    value = (res or {}).get("value") or {}
    info = (((value.get("data") or {}).get("parsed") or {}).get("info")) or {}
    if not info:
        return {}
    return {"mint_authority": info.get("mintAuthority"),
            "freeze_authority": info.get("freezeAuthority"),
            "decimals": info.get("decimals")}


# ── состояние ────────────────────────────────────────────────────────────────
def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            backup = STATE_PATH.with_name(
                "%s.corrupt-%s" % (STATE_PATH.name, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")))
            try:
                STATE_PATH.replace(backup)
                print("повреждённый снапшот сохранён: %s (%s)" % (backup, exc), file=sys.stderr)
            except OSError as backup_exc:
                print("снапшот повреждён и не изолирован: %s" % backup_exc, file=sys.stderr)
        except OSError as exc:
            print("снапшот не прочитан: %s" % exc, file=sys.stderr)
    return {"tokens": {}}


def save_state(state: dict) -> bool:
    """Атомарная запись снапшота (CP-5: tmp → replace)."""
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(STATE_PATH)
        return True
    except OSError as exc:
        print("снапшот не сохранён: %s" % exc, file=sys.stderr)
        return False


# ── форматирование ───────────────────────────────────────────────────────────
def fp(v):
    v = _f(v)
    if not v:
        return "н/д"
    return ("$%.6f" % v) if v >= 0.001 else ("$%.8f" % v)


def fu(v):
    v = _f(v)
    if v >= 1_000_000:
        return "$%.2f млн" % (v / 1_000_000)
    if v >= 1_000:
        return "$%.1f тыс." % (v / 1_000)
    return "$%.0f" % v


def fnum(v):
    try:
        return "{:,}".format(int(float(v))).replace(",", " ")
    except (TypeError, ValueError):
        return "н/д"


def short(mint: str) -> str:
    return mint[:6] + "…" + mint[-4:]


def ratio_tag(r):
    if r is None:
        return "нет данных"
    if r >= 1.3:
        return "покупки доминируют"
    if r < SELL_RATIO:
        return "продажи доминируют ⚠️"
    return "смешанно"


# ── алерты ───────────────────────────────────────────────────────────────────
def can_alert(tstate: dict, kind: str, cooldown_min: float | None = None) -> bool:
    last = (tstate.get("last_alert") or {}).get(kind)
    if not last:
        return True
    try:
        ts = datetime.fromisoformat(last)
    except ValueError:
        return True
    minutes = ALERT_COOLDOWN_MIN if cooldown_min is None else cooldown_min
    return (datetime.now(timezone.utc) - ts) >= timedelta(minutes=minutes)


def mark_alert(tstate: dict, kind: str) -> None:
    tstate.setdefault("last_alert", {})[kind] = datetime.now(timezone.utc).isoformat()


def _snap_ago(snaps, now, hours):
    target = now - timedelta(hours=hours)
    cands = [s for s in snaps if datetime.fromisoformat(s["ts"]) <= target]
    if cands:
        return cands[-1]
    return snaps[0] if snaps else None


def _span_h(snap, now):
    """Возраст опорного тика в часах — сколько сравнение реально покрывает."""
    if not snap:
        return None
    try:
        return (now - datetime.fromisoformat(snap["ts"])).total_seconds() / 3600.0
    except (KeyError, ValueError, TypeError):
        return None


def _period_label(snap, now):
    """Подпись периода по фактическому возрасту тика, а не по желаемому окну.

    У токена моложе суток суточной истории нет: _snap_ago() отдаёт самый
    старый тик, и подпись «сутки назад» становится ложью в отчёте (MARS,
    03.12.2026: первый тик за 55 мин до алерта)."""
    h = _span_h(snap, now)
    if h is None:
        return None
    if h < 2.0:
        return "%d мин" % max(1, int(round(h * 60)))
    if h < 23.4:
        return ("%.1f ч" % h).replace(".", ",")
    return "сутки"


def _prune_poisoned(snaps, price, liq):
    """Убирает из истории тики, записанные по битой USD-оценке пары.

    Скачок цены или ликвидности больше SANITY_JUMP_X раз — это не рынок, а
    артефакт источника: такой тик остаётся в серии и потом 24 ч выдаёт ложные
    «падение цены» и «слив ликвидности» на возврате к достоверной цифре.
    """
    keep, dropped = [], 0
    for s in snaps:
        sp, sl = _f(s.get("price")), _f(s.get("liq"))
        bad = False
        if price and sp and max(sp, price) / min(sp, price) > SANITY_JUMP_X:
            bad = True
        if liq and sl and max(sl, liq) / min(sl, liq) > SANITY_JUMP_X:
            bad = True
        if bad:
            dropped += 1
        else:
            keep.append(s)
    return keep, dropped


def handle_token(cfg: dict, state: dict) -> list:
    """Проверяет один токен; возвращает список сообщений к отправке."""
    mint = cfg["mint"]
    ts = state.setdefault("tokens", {}).setdefault(mint, {"snapshots": [], "last_alert": {}})
    msgs = []

    dex = fetch_dex(mint)
    if not dex.get("ok") or dex.get("price") is None:
        return msgs  # источник молчит — тишина, не спамим

    price, liq, vol24 = _f(dex["price"]), _f(dex["liq"]), _f(dex["vol24"])
    now = datetime.now(timezone.utc)
    snaps = ts.get("snapshots") or []
    stamp = now_bk().strftime("%d.%m %H:%M")

    # история: битые тики (USD-оценка пары через экзотическую валюту) не храним
    snaps, dropped = _prune_poisoned(snaps, price, liq)
    if dropped:
        print("%s: из истории убрано %d тиков с битой USD-оценкой пары" % (cfg["symbol"], dropped),
              file=sys.stderr)

    # санити-гейт: скачок больше ×10 за тик — аномалия источника, а не рынок
    prev_price = _f(ts.get("last_price"))
    anomaly = bool(prev_price and price and max(price, prev_price) / min(price, prev_price) > SANITY_JUMP_X)
    if anomaly:
        print("%s: аномалия источника — цена %s против %s предыдущего тика (×%.0f), "
              "алерты по цене подавлены, база пересчитана"
              % (cfg["symbol"], fp(price), fp(prev_price),
                 max(price, prev_price) / min(price, prev_price)), file=sys.stderr)

    # смена методики: цифры старой серии считались по всем парам (включая битые),
    # сравнивать их с новыми нельзя — иначе ложное «ликвидность уходит» на ровном месте
    rebase = ts.get("metric_version") != METRIC_VERSION
    if rebase:
        print("%s: методика расчёта v%s → v%d — старая история несравнима, серия начата заново, "
              "алерты по истории пропущены на один тик"
              % (cfg["symbol"], ts.get("metric_version") or 1, METRIC_VERSION), file=sys.stderr)
        ts["snapshots"] = snaps = []
    ts["metric_version"] = METRIC_VERSION

    auth = ts.get("authorities") or fetch_authorities(mint)
    if auth:
        ts["authorities"] = auth

    # первое касание: база + объявление владельцу, что наблюдение живо
    if not ts.get("announced"):
        sup = fetch_supply(mint)
        ts["announced"] = now_bk().isoformat()
        if sup:
            ts["base_supply"] = sup
        msgs.append(
            "👀 ВЗЯТ ПОД НАБЛЮДЕНИЕ: %s\n"
            "🪙 Минт: %s\n"
            "💵 Цена: %s | Капитализация: %s\n"
            "💧 Ликвидность (по парам SOL/USDC/USDT): %s | Объём 24ч: %s\n"
            "🛠 Пар: %d на %d DEX | Права минта: %s | Права заморозки: %s\n"
            "📦 Саплай: %s токенов\n"
            "ℹ️ Контекст: %s\n"
            "🔔 Дальше молчу и пишу только при аномалии: резкое движение цены, слив "
            "ликвидности, всплеск объёма, перевес продаж, изменение саплая, размножение пар. "
            "Раз в сутки в 09:00 (Бишкек) — короткая сводка."
            % (cfg["symbol"], short(mint), fp(price), fu(dex.get("mc")), fu(liq), fu(vol24),
               dex["pairs"], dex["dexes"],
               "н/д" if not auth else ("отозваны ✅" if auth.get("mint_authority") is None else "АКТИВНЫ ⚠️"),
               "н/д" if not auth else ("отозваны ✅" if auth.get("freeze_authority") is None else "АКТИВНЫ ⚠️"),
               fnum(ts.get("base_supply") or 0), cfg.get("history") or "нет"))

    s1h, s24h = _snap_ago(snaps, now, 1), _snap_ago(snaps, now, 24)

    # 1. резкое движение цены (при аномалии источника не сравниваем — база битая)
    for kind, snap, th in (("price_1h", s1h, PRICE_FAST_PCT),
                           ("price_24h", s24h, PRICE_DAY_PCT)):
        if anomaly or not can_alert(ts, kind):
            continue
        ref = _f((snap or {}).get("price"))
        if not ref:
            continue
        delta = (price - ref) / ref * 100.0
        if abs(delta) >= th:
            label = "за %s" % (_period_label(snap, now) or "период")
            msgs.append(
                "%s ЦЕНЫ: %s (%s)\n"
                "💵 %s → %s (%+.1f%%)\n"
                "💰 Капитализация: %s | Ликвидность: %s | Объём 24ч: %s\n"
                "📊 Покупок/продаж 24ч: %s/%s — %s\n"
                "⏱ %s Бишкек"
                % ("🚀 РОСТ" if delta > 0 else "📉 ПАДЕНИЕ", cfg["symbol"], label,
                   fp(ref), fp(price), delta, fu(dex.get("mc")), fu(liq), fu(vol24),
                   fnum(dex.get("buys")), fnum(dex.get("sells")), ratio_tag(dex.get("ratio")),
                   stamp))
            mark_alert(ts, kind)
            break

    # 1b. пара вне расчёта — экзотическая котировка с «ликвидностью» больше чистых пар
    top_exotic = dex.get("exotic_top")
    if top_exotic and liq and _f(top_exotic.get("liq")) >= EXOTIC_LIQ_X * liq:
        seen = ts.setdefault("exotic_seen", {})
        if top_exotic.get("pair") and top_exotic["pair"] not in seen:
            seen[top_exotic["pair"]] = now.isoformat()
            if len(seen) > 50:      # держим журнал коротким
                for old in sorted(seen, key=lambda k: seen[k])[:-50]:
                    seen.pop(old, None)
            diverg = (_f(top_exotic.get("price")) / price) if price else 0.0
            role = top_exotic.get("role")
            msgs.append(
                "🧪 ПАРА ВНЕ РАСЧЁТА: %s\n"
                "🛠 %s %s/%s — «ликвидность» %s против %s по парам SOL/USDC/USDT\n"
                "💵 Её priceUsd: %s%s\n"
                "🔎 Что это значит: %s Наша цена — %s (медиана по парам SOL/USDC/USDT),\n"
                "   MC и ликвидность считаются без этой пары — на витрине DexScreener цифры\n"
                "   по токену могут быть в разы больше.\n"
                "🪙 Пара: %s\n"
                "🔗 %s\n"
                "⏱ %s Бишкек"
                % (cfg["symbol"], top_exotic.get("dex"), top_exotic.get("quote"),
                   cfg["symbol"] if role == "base" else "вне расчёта",
                   fu(top_exotic.get("liq")), fu(liq), fp(top_exotic.get("price")),
                   (" — против %s у нас (расхождение ×%.0f)" % (fp(price), diverg)) if (diverg >= SANITY_JUMP_X and role == "base") else "",
                   ("наш токен в этой паре котируемый — её USD-цифры к нашей цене вообще не относятся."
                    if role != "base" else
                    "USD-оценка такой пары у DexScreener считается через курс экзотической "
                    "валюты и бывает битой (19.11 meteora CLAUDIA/MM: priceUsd $61.15 при "
                    "реальных $0.0064, MC $58 млрд против реальных ~$6 млн)."),
                   fp(price), top_exotic.get("pair"), top_exotic.get("url") or "н/д", stamp))

    # 2. слив ликвидности
    if can_alert(ts, "liq"):
        ref_liq = _f((s24h or {}).get("liq"))
        peak = max([_f(s.get("liq")) for s in snaps] + [liq]) if snaps else liq
        d_ref = (liq - ref_liq) / ref_liq * 100.0 if ref_liq else 0.0
        d_peak = (liq - peak) / peak * 100.0 if peak else 0.0
        if ref_liq and (d_ref <= -LIQ_DROP_PCT or d_peak <= -LIQ_DROP_PCT):
            ref_lbl = _period_label(s24h, now) or "период"
            hist_lbl = _period_label(snaps[0], now) if snaps else None
            peak_lbl = ("От суточного максимума"
                        if (hist_lbl or "сутки") == "сутки"
                        else "От максимума за %s наблюдения" % hist_lbl)
            msgs.append(
                "⚠️ ЛИКВИДНОСТЬ УХОДИТ: %s\n"
                "💧 Сейчас: %s | %s назад: %s (%+.1f%%)\n"
                "📉 %s (%s): %+.1f%%\n"
                "💵 Цена: %s | Объём 24ч: %s\n"
                "🔎 Что это значит: ликвидность выводят из пула — падение цены идёт без "
                "сопротивления, вплоть до полного вывода (rug). Проверьте пул вручную.\n"
                "🔗 %s\n"
                "⏱ %s Бишкек"
                % (cfg["symbol"], fu(liq), ref_lbl, fu(ref_liq), d_ref, peak_lbl, fu(peak), d_peak,
                   fp(price), fu(vol24), dex.get("pool_url") or "н/д", stamp))
            mark_alert(ts, "liq")

    # 3. всплеск объёма
    age_h = _age_h(dex)
    if can_alert(ts, "vol") and vol24 > 0 and (age_h is None or age_h >= MIN_HISTORY_H):
        avg_h = vol24 / 24.0
        if avg_h > 0 and _f(dex.get("vol1h")) >= VOL_SPIKE_X * avg_h:
            msgs.append(
                "🔊 ВСПЛЕСК ОБЪЁМА: %s\n"
                "📊 За последний час: %s | средний час за сутки: %s (в %.1f раза больше)\n"
                "💵 Цена: %s (%+.1f%% за час, %+.1f%% за сутки)\n"
                "🤝 Сделки за сутки: %s покупок / %s продаж\n"
                "🔎 Что это значит: в рынок пришли деньги — либо разгон на новостях, либо "
                "крупный слив в стакан (смотрите сторону по цене).\n"
                "⏱ %s Бишкек"
                % (cfg["symbol"], fu(dex.get("vol1h")), fu(avg_h),
                   _f(dex.get("vol1h")) / avg_h, fp(price), dex.get("chg_1h") or 0,
                   dex.get("chg_24h") or 0, fnum(dex.get("buys")), fnum(dex.get("sells")), stamp))
            mark_alert(ts, "vol")

    # 4. перевес продаж
    ratio = dex.get("ratio")
    if can_alert(ts, "sell") and vol24 >= SELL_MIN_VOL and ratio is not None and ratio < SELL_RATIO:
        msgs.append(
            "🔻 ПЕРЕВЕС ПРОДАЖ: %s\n"
            "🤝 За сутки: %s покупок / %s продаж (соотношение %.2f)\n"
            "💵 Цена: %s (%+.1f%% за сутки) | Объём 24ч: %s\n"
            "🔎 Что это значит: при таком объёме продавцы активно выходят — рост держится "
            "на встречных покупках, риск продолжения вниз.\n"
            "⏱ %s Бишкек"
            % (cfg["symbol"], fnum(dex.get("buys")), fnum(dex.get("sells")), ratio,
               fp(price), dex.get("chg_24h") or 0, fu(vol24), stamp))
        mark_alert(ts, "sell")

    # 5. изменение саплая (сжигание печью / допечатка)
    sup = fetch_supply(mint)
    if sup:
        base = ts.get("base_supply")
        if base:
            d_sup = (sup - _f(base)) / _f(base) * 100.0 if _f(base) else 0.0
            if abs(d_sup) >= SUPPLY_CHANGE_PCT and can_alert(ts, "supply"):
                msgs.append(
                    "%s САПЛАЯ: %s\n"
                    "📦 %s → %s токенов (%+.2f%%)\n"
                    "🔎 Что это значит: сжигание уменьшает число токенов (дефляция, цену "
                    "само по себе не двигает); допечатка возможна только при живых правах "
                    "минта — это угроза размытия доли.\n"
                    "⏱ %s Бишкек"
                    % ("🔥 СЖИГАНИЕ" if d_sup < 0 else "⚠️ ДОПЕЧАТКА", cfg["symbol"],
                       fnum(base), fnum(sup), d_sup, stamp))
                mark_alert(ts, "supply")
        ts["base_supply"] = sup

    # 6. размножение пар (в пайплайне RAB9 — признак кабала)
    if can_alert(ts, "pairs") and len(snaps) >= 4:
        oldest = _snap_ago(snaps, now, 24) or snaps[0]
        grew = dex["pairs"] - int(oldest.get("pairs") or dex["pairs"])
        if grew >= NEW_PAIRS_24H:
            window_h = (now - datetime.fromisoformat(oldest["ts"])).total_seconds() / 3600.0
            msgs.append(
                "🧬 РАЗМНОЖЕНИЕ ПАР: %s\n"
                "🛠 Пар: %d → %d (+%d за %.0f ч), DEX-ов: %d\n"
                "💵 Цена: %s | Ликвидность: %s | Объём 24ч: %s\n"
                "🔎 Что это значит: новые пулы на разных DEX — в нашем пайплайне это "
                "признак кабала (по этому токену 08.11 был алерт CABAL_EXPLOSION). "
                "Проверяем, не размазывают ли объём по пулам.\n"
                "⏱ %s Бишкек"
                % (cfg["symbol"], int(oldest.get("pairs") or 0), dex["pairs"], grew,
                   window_h, dex["dexes"], fp(price), fu(liq), fu(vol24), stamp))
            mark_alert(ts, "pairs")

    ts["last_price"] = price
    ts["last_liq"] = liq
    snaps.append({"ts": now.isoformat(), "price": price, "liq": liq,
                  "vol24": vol24, "pairs": dex["pairs"]})
    ts["snapshots"] = snaps[-SNAPSHOT_KEEP:]  # ~50 ч при тике раз в 5 мин
    return msgs


# ── ранний сигнал по объёму (3b, 02.12.2026) ─────────────────────────────────
def fetch_5m_candles(pool: str) -> list:
    """Закрытые 5-мин свечи пула: [(ts, close, volume), ...] по времени вперёд.

    Последняя свеча в ответе GeckoTerminal ещё не закрыта — её отбрасываем
    в volume_burst_signal, чтобы не сравнивать неполный объём с медианой суток.
    """
    try:
        data = _gt_json(GT_OHLCV_5M % pool)
        raw = ((data.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    except Exception:  # noqa: BLE001 — витрина недоступна: тишина
        return []
    out = []
    for c in raw:
        try:
            out.append((int(c[0]), _f(c[4]), _f(c[5])))
        except (IndexError, TypeError, ValueError):
            continue
    out.sort(key=lambda r: r[0])
    return out


def fetch_pool_trades(pool: str) -> list:
    """Последние сделки пула: [(время_utc, кошелёк, usd, kind), ...].

    GeckoTerminal отдаёт до 300 последних сделок — этого хватает, чтобы увидеть
    скорость и «пыль» бот-фермы. Витрина недоступна — пустой список, тишина.
    """
    try:
        data = _gt_json(GT_TRADES % pool)
    except Exception:  # noqa: BLE001 — витрина недоступна: тишина
        return []
    out = []
    for item in (data.get("data") or []):
        attrs = (item or {}).get("attributes") or {}
        ts, wallet = attrs.get("block_timestamp"), attrs.get("tx_from_address")
        if not ts or not wallet:
            continue
        out.append((ts, wallet, _f(attrs.get("volume_in_usd")), attrs.get("kind") or ""))
    return out


def _epoch(iso: str) -> float:
    """ISO-время GeckoTerminal в секунды; битая строка — 0."""
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def farm_signature(trades: list, prev_wallets=None) -> dict:
    """Признаки накрутки объёма: скорость сделок, «пыль» и повторяемость кошельков.

    Розница не делает сотни сделок за минуту одними и теми же кошельками и не
    платит меньше доллара за сделку — это работа бота. Флаг ставится, только
    когда совпали все три признака; повторяемость проверяется, если есть с чем
    сравнить (первый тик её не знает — тогда решают скорость и пыль).
    """
    n = len(trades)
    if n < FARM_MIN_TRADES:
        return {"ok": False, "n": n}
    stamps = [_epoch(t[0]) for t in trades]
    span = max(1.0, max(stamps) - min(stamps))
    tps = n / span
    dust_pct = sum(1 for t in trades if t[2] < 1.0) / n * 100.0
    wallets = {t[1] for t in trades}
    overlap_pct = None
    if prev_wallets:
        prev = set(prev_wallets)
        overlap_pct = len(wallets & prev) / len(wallets) * 100.0 if wallets else 0.0
    flagged = (tps >= FARM_MIN_TPS and dust_pct >= FARM_DUST_PCT
               and (overlap_pct is None or overlap_pct >= FARM_OVERLAP_PCT))
    return {"ok": True, "n": n, "span_s": span, "tps": tps, "dust_pct": dust_pct,
            "overlap_pct": overlap_pct, "wallets": sorted(wallets)[:FARM_WALLETS_KEEP],
            "flagged": flagged}


def _percentile(values, pct: float) -> float:
    """Перцентиль по положительным значениям (линейная интерполяция)."""
    vals = sorted(v for v in values if v > 0)
    if not vals:
        return 0.0
    k = (len(vals) - 1) * pct / 100.0
    lo_i = int(k)
    hi_i = min(lo_i + 1, len(vals) - 1)
    return vals[lo_i] + (vals[hi_i] - vals[lo_i]) * (k - lo_i)


def _volume_profile(closed: list, lookback: int = VOL_LOOKBACK) -> tuple:
    """Медиана и p95 объёмов суток — по свечам ДО оцениваемой."""
    vols = [v for _, _, v in closed[-lookback:] if v > 0]
    if len(vols) < VOL_MIN_CANDLES:
        return 0.0, 0.0
    return _median(vols), _percentile(vols, 95)


def ignition_signal(candles: list) -> dict | None:
    """ЗАПАЛ: объём закрытой свечи резко выше обычного И цена уже пошла.

    Порог не фиксированный: max(3× медианы суток, 0,7× p95 суток). Калибровка
    по самому токену гасит шум ликвидных пар (у CLAUDIA p95 ≈ 6× медианы).
    Чистая функция — проверяется юнит-тестами.
    """
    if len(candles) < VOL_MIN_CANDLES + 2:
        return None
    closed = candles[:-1]                      # последняя свеча ещё не закрыта
    last, prev = closed[-1], closed[-2]
    med, p95 = _volume_profile(closed[:-1])
    if med <= 0:
        return None
    bar = max(VOL_IGNITE_X * med, VOL_IGNITE_P95_K * p95)
    chg = (last[1] - prev[1]) / prev[1] * 100.0 if prev[1] else 0.0
    if last[2] < bar or last[2] < VOL_MIN_USD or chg < VOL_IGNITE_PCT:
        return None
    return {"ts": last[0], "close": last[1], "vol": last[2], "median": med,
            "p95": p95, "bar": bar, "x": last[2] / med, "chg_pct": chg}


def quiet_accum_signal(candles: list) -> dict | None:
    """ТИХИЙ НАБОР: рост за 30 минут БЕЗ вспышки объёма (объём 0,8–2,5× медианы).

    02.12 у JOB с 19:30 до 20:05 цена прошла +26,1% на объёме 0,7–1,5× медианы,
    и только в 20:05 пришёл запал. Это самый ранний механический признак.
    """
    if len(candles) < VOL_MIN_CANDLES + 8:
        return None
    closed = candles[:-1]
    win = closed[-6:]                          # 30 минут
    start = closed[-7][1]
    med, _ = _volume_profile(closed[:-6])
    if med <= 0 or not start:
        return None
    chg = (closed[-1][1] / start - 1) * 100.0
    v30 = sum(v for _, _, v in win)
    ratio = v30 / (med * 6)
    if chg < VOL_QUIET_PCT or not (VOL_QUIET_MIN_X <= ratio <= VOL_QUIET_MAX_X):
        return None
    if v30 < VOL_MIN_USD:                     # +8% на $300 оборота — не сигнал
        return None
    return {"ts": closed[-1][0], "close": closed[-1][1], "chg_pct": chg,
            "vol30": v30, "ratio": ratio, "median": med}


def volume_anomaly_signal(candles: list) -> dict | None:
    """АНОМАЛИЯ: объём закрытой свечи ≥10× медианы суток при ЛЮБОМ движении цены.

    Раньше здесь требовалась плоская цена (|Δ|≤10%) — на истории JOB такое
    правило дало 6 срабатываний и ни одного хода +15%: оно ловило разгрузку
    после движения. Направление теперь сообщается в тексте, а не отсекается.
    """
    if len(candles) < VOL_MIN_CANDLES + 1:
        return None
    closed = candles[:-1]
    last, prev = closed[-1], closed[-2]
    med, _ = _volume_profile(closed[:-1])
    if med <= 0 or last[2] < VOL_ANOMALY_X * med or last[2] < VOL_MIN_USD:
        return None
    chg = (last[1] - prev[1]) / prev[1] * 100.0 if prev[1] else 0.0
    return {"ts": last[0], "close": last[1], "vol": last[2], "median": med,
            "x": last[2] / med, "chg_pct": chg}


def _x_times(x: float) -> str:
    """«в 12 раз» / «в 3 раза» — согласование числа с существительным."""
    n = int(round(x))
    tail = "раза" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "раз"
    return "в %d %s" % (n, tail)


def handle_volume_alerts(cfg: dict, state: dict) -> list:
    """Один токен VOLUME_WATCH: запал → тихий набор → аномалия, не больше одного за тик."""
    mint = cfg["mint"]
    ts = state.setdefault("volume_watch", {}).setdefault(mint, {"last_alert": {}})
    dex = fetch_dex(mint)
    if not dex.get("ok"):
        return []
    pool = ts.get("pool") or dex.get("pool_address")
    if not pool:
        return []
    ts["pool"] = pool
    stamp = now_bk().strftime("%d.%m %H:%M")
    money = "💰 Капитализация: %s | Ликвидность: %s | Объём 24ч: %s\n" % (
        fu(dex.get("mc")), fu(dex.get("liq")), fu(dex.get("vol24")))
    link = "🔗 %s\n⏱ %s Бишкек" % (dex.get("pool_url") or "н/д", stamp)

    # Бот-ферма: накрутка объёма и счётчика сделок (разбор MARS 03.12.2026).
    lead = []
    # Темп сделок из DexScreener — бесплатный предфильтр: у GeckoTerminal жёсткий
    # лимит (429 после 2–3 запросов подряд), поэтому поштучные сделки тянем только
    # когда темп уже не ниже порога фермы. Иначе контур молчал бы на лимите.
    farm_rate = _f(dex.get("tx5")) / 300.0
    farm = {}
    prev_farm = ts.get("farm") or {}
    if farm_rate >= FARM_TX_RATE_GATE:
        farm = farm_signature(fetch_pool_trades(pool), (prev_farm.get("seen") or {}))
    if farm.get("ok"):
        # Окно сделок (~70 с) короче тика (5 мин), поэтому «те же кошельки» считаем
        # по накопленному набору за час, а не по одному прошлому срезу.
        now_ts = time.time()
        seen = {w: t for w, t in (prev_farm.get("seen") or {}).items()
                if now_ts - t <= FARM_WALLET_TTL_MIN * 60}
        for wallet in farm["wallets"]:
            seen[wallet] = now_ts
        if len(seen) > FARM_WALLETS_KEEP:
            seen = dict(sorted(seen.items(), key=lambda kv: kv[1], reverse=True)[:FARM_WALLETS_KEEP])
        ts["farm"] = {"t": now_bk().isoformat(), "n": farm["n"],
                      "tps": round(farm["tps"], 2), "dust_pct": round(farm["dust_pct"], 1),
                      "overlap_pct": (round(farm["overlap_pct"], 1)
                                      if farm["overlap_pct"] is not None else None),
                      "wallets": farm["wallets"], "seen": seen}
        if farm["flagged"] and can_alert(ts, "farm", FARM_COOLDOWN_MIN):
            mark_alert(ts, "farm")
            overlap_line = ("🔁 %.0f%% кошельков уже встречались в этом пуле за последний час\n"
                            % farm["overlap_pct"]
                            if farm["overlap_pct"] is not None else "")
            lead.append(
                "🤖 БОТ-ФЕРМА: %s\n"
                "📊 %d сделок за %.0f с — %.1f в секунду\n"
                "💸 %.0f%% сделок дешевле $1, кошельков в срезе: %d\n"
                "%s"
                "📌 Это накрутка объёма: цена может двигаться на пустом месте. Не вход.\n"
                "%s"
                "%s"
                % (cfg["symbol"], farm["n"], farm["span_s"], farm["tps"],
                   farm["dust_pct"], len(farm["wallets"]), overlap_line, money, link))

    # Свечи нужны только сигналам разгона; бот-ферма проверяется выше и без них.
    candles = fetch_5m_candles(pool)
    if not candles:
        return lead

    ign = ignition_signal(candles)
    if ign and can_alert(ts, "ignite", VOL_IGNITE_COOLDOWN_MIN):
        mark_alert(ts, "ignite")
        mark_alert(ts, "quiet")     # после запала «тихий набор» уже не актуален
        return lead + [
            "🚀 ЗАПАЛ: %s\n"
            "📊 5 мин: объём %s — %s выше медианы суток (%s), цена уже пошла\n"
            "💵 Свеча %+.1f%%, цена %s\n"
            "%s"
            "📌 История JOB (13 дней, 7 разгонов): после запала медиана хода +8,9%% за 2 ч, "
            "29%% сигналов дают ≥+15%%, но медианная просадка −6,4%% — это «смотреть», не вход.\n"
            "%s"
            % (cfg["symbol"], fu(ign["vol"]), _x_times(ign["x"]), fu(ign["median"]),
               ign["chg_pct"], fp(ign["close"]), money, link)
        ]

    quiet = quiet_accum_signal(candles)
    if quiet and can_alert(ts, "quiet", VOL_QUIET_COOLDOWN_MIN):
        mark_alert(ts, "quiet")
        return lead + [
            "🤫 ТИХИЙ НАБОР: %s\n"
            "📈 +%.1f%% за 30 минут при объёме %.1f× медианы суток (%s) — рост без вспышки\n"
            "💵 Цена %s\n"
            "%s"
            "📌 Так начинался разгон JOB 02.12: +26,1%% за 35 минут ДО первого всплеска объёма.\n"
            "%s"
            % (cfg["symbol"], quiet["chg_pct"], quiet["ratio"], fu(quiet["median"]),
               fp(quiet["close"]), money, link)
        ]

    anom = volume_anomaly_signal(candles)
    if anom and can_alert(ts, "anomaly", VOL_ANOMALY_COOLDOWN_MIN):
        mark_alert(ts, "anomaly")
        hint = ("объём при падении — похоже на разгрузку/слив"
                if anom["chg_pct"] < 0 else "объём растёт вместе с ценой")
        return lead + [
            "⚡ АНОМАЛИЯ ОБЪЁМА: %s\n"
            "📊 5 мин: %s — %s выше медианы суток (%s)\n"
            "💵 Цена %s (%+.1f%% за 5 мин): %s\n"
            "%s"
            "📌 Сама по себе аномалия о разгоне не говорит — смотрим следующие минуты.\n"
            "%s"
            % (cfg["symbol"], fu(anom["vol"]), _x_times(anom["x"]), fu(anom["median"]),
               fp(anom["close"]), anom["chg_pct"], hint, money, link)
        ]
    return lead


def maybe_digest(cfg: dict, state: dict) -> list:

    """Короткая суточная сводка в 04:00 UTC (09:00 Бишкек)."""
    mint = cfg["mint"]
    ts = state.setdefault("tokens", {}).setdefault(mint, {})
    now = datetime.now(timezone.utc)
    if now.hour != DIGEST_UTC_HOUR:
        return []
    today = now_bk().strftime("%Y-%m-%d")
    if ts.get("last_digest") == today:
        return []
    dex = fetch_dex(mint)
    if not dex.get("ok") or dex.get("price") is None:
        return []
    ts["last_digest"] = today
    ratio = dex.get("ratio")
    chg = dex.get("chg_24h") or 0
    if chg >= DIGEST_TREND_PCT and _f(ratio) >= 1.0:
        verdict = "🟢 РАЗОГРЕВ — цена растёт на покупках"
    elif chg <= -DIGEST_TREND_PCT:
        verdict = "🔴 ОТКАТ — за сутки заметное падение"
    elif ratio is not None and ratio < SELL_RATIO:
        verdict = "🟡 СЛАБОСТЬ — продажи перевешивают"
    else:
        verdict = "⚪ БОКОВИК — выраженного перевеса нет"
    exotic_line = ""
    exotic_n = _f(dex.get("exotic_pairs"))
    if exotic_n:
        exotic_line = ("🧪 Вне расчёта: %d пар с экзотической котировкой — их «ликвидность» %s "
                       "по данным DexScreener в цену/MC/ликвидность не входит\n"
                       % (int(exotic_n), fu(dex.get("exotic_liq"))))
    return [
        "🗒 СВОДКА ЗА СУТКИ — %s\n"
        "💵 Цена: %s (%+.1f%% за 24ч) | Капитализация: %s\n"
        "💧 Ликвидность: %s | Объём 24ч: %s\n"
        "🤝 Сделки 24ч: %s покупок / %s продаж\n"
        "🛠 Пар: %d на %d DEX\n"
        "%s"
        "📌 Вердикт: %s\n"
        "📎 %s"
        % (cfg["symbol"], fp(dex.get("price")), chg, fu(dex.get("mc")), fu(dex.get("liq")),
           fu(dex.get("vol24")), fnum(dex.get("buys")), fnum(dex.get("sells")),
           dex["pairs"], dex["dexes"], exotic_line, verdict, dex.get("pool_url") or "")
    ]


def main() -> int:
    state = load_state()
    out: list = []
    for cfg in TOKENS:
        try:
            out.extend(handle_token(cfg, state))
            out.extend(maybe_digest(cfg, state))
        except Exception as exc:  # noqa: BLE001 — один токен не должен ломать остальные
            print("%s: %s" % (cfg.get("symbol"), exc), file=sys.stderr)
    alerts: list = []
    for cfg in VOLUME_WATCH:
        try:
            alerts.extend(handle_volume_alerts(cfg, state))
        except Exception as exc:  # noqa: BLE001 — один токен не должен ломать остальные
            print("%s: %s" % (cfg.get("symbol"), exc), file=sys.stderr)
    if len(alerts) > VOL_ALERTS_MAX_PER_RUN:
        print("сигналов разгона %d — отправляю первые %d из них"
              % (len(alerts), VOL_ALERTS_MAX_PER_RUN), file=sys.stderr)
        alerts = alerts[:VOL_ALERTS_MAX_PER_RUN]
    out.extend(alerts)
    if not save_state(state):
        print("сообщения подавлены: состояние не удалось сохранить", file=sys.stderr)
        return 1
    for msg in out:
        print(msg)          # stdout → доставка кроном (deliver=telegram)
    return 0


if __name__ == "__main__":
    sys.exit(main())
