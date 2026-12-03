import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "token_watch.py"
SPEC = importlib.util.spec_from_file_location("token_watch", MODULE_PATH)
token_watch = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(token_watch)


def dex_data(chg_24h=0.0, ratio=1.0):
    return {
        "ok": True,
        "price": 0.01,
        "mc": 1_000_000,
        "liq": 100_000,
        "vol24": 24_000,
        "vol1h": 0,
        "chg_1h": 0,
        "chg_24h": chg_24h,
        "buys": 10,
        "sells": 10,
        "tx5": 0,
        "ratio": ratio,
        "pairs": 1,
        "dexes": 1,
        "pool_url": "https://example.invalid/pool",
    }


def test_rpc_failure_on_first_tick_is_unknown_and_retried(monkeypatch):
    state = {"tokens": {}}
    calls = []
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: dex_data())
    monkeypatch.setattr(token_watch, "fetch_supply", lambda mint: 1_000_000)
    monkeypatch.setattr(token_watch, "fetch_authorities", lambda mint: calls.append(mint) or {})

    messages = token_watch.handle_token(token_watch.TOKENS[0], state)
    assert "Права минта: н/д | Права заморозки: н/д" in messages[0]
    assert "отозваны ✅" not in messages[0]
    token_state = state["tokens"][token_watch.TOKENS[0]["mint"]]
    assert "authorities" not in token_state

    token_watch.handle_token(token_watch.TOKENS[0], state)
    assert len(calls) == 2


def test_corrupt_state_is_backed_up_and_second_run_does_not_announce(monkeypatch, tmp_path, capsys):
    state_path = tmp_path / "token_watch_state.json"
    state_path.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(token_watch, "STATE_PATH", state_path)
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: dex_data())
    monkeypatch.setattr(token_watch, "fetch_supply", lambda mint: 1_000_000)
    monkeypatch.setattr(token_watch, "fetch_authorities", lambda mint: {
        "mint_authority": None, "freeze_authority": None, "decimals": 6
    })
    monkeypatch.setattr(token_watch, "maybe_digest", lambda cfg, state: [])

    assert token_watch.main() == 0
    first = capsys.readouterr()
    assert "ВЗЯТ ПОД НАБЛЮДЕНИЕ" in first.out
    assert "повреждённый снапшот сохранён" in first.err
    assert list(tmp_path.glob("token_watch_state.json.corrupt-*"))

    assert token_watch.main() == 0
    second = capsys.readouterr()
    assert "ВЗЯТ ПОД НАБЛЮДЕНИЕ" not in second.out
    assert second.out == ""


def test_unwritable_state_suppresses_messages(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(token_watch, "STATE_PATH", tmp_path / "token_watch_state.json")
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: dex_data())
    monkeypatch.setattr(token_watch, "fetch_supply", lambda mint: 1_000_000)
    monkeypatch.setattr(token_watch, "fetch_authorities", lambda mint: {})
    monkeypatch.setattr(token_watch, "maybe_digest", lambda cfg, state: [])
    monkeypatch.setattr(token_watch, "save_state", lambda state: False)

    assert token_watch.main() == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "сообщения подавлены" in captured.err


def test_digest_verdict_uses_unchanged_fifteen_percent_threshold(monkeypatch):
    class DigestTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 19, token_watch.DIGEST_UTC_HOUR, tzinfo=timezone.utc)

    monkeypatch.setattr(token_watch, "datetime", DigestTime)
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: dex_data(15.0, 1.0))
    state = {"tokens": {}}

    assert token_watch.DIGEST_TREND_PCT == 15.0
    assert "🟢 РАЗОГРЕВ" in token_watch.maybe_digest(token_watch.TOKENS[0], state)[0]

    state = {"tokens": {}}
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: dex_data(-15.0, 1.0))
    assert "🔴 ОТКАТ" in token_watch.maybe_digest(token_watch.TOKENS[0], state)[0]


# ── 19.11.2026: битая USD-оценка пары (meteora CLAUDIA/MM) ───────────────────
# Живые цифры того инцидента: DexScreener отдал для пары CLAUDIA/MM priceUsd
# $61.15 и «ликвидность» $9.98 млн, потому что считал USD через курс MM (~$10),
# тогда как сам MM на своих пулах стоил $0.00104. По ликвидности эта запись
# «побеждала» настоящие SOL-пулы ($0.0064) и уводила цену/MC/ликвидность в отчёт.

CLAUDIA_MINT = "2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM"
MM_POOL = "62PhjxDxRhoTTQFdz7mbLsd655FFdR7yvu3qJXhjZxKP"
SOL_POOL = "Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr"


def _pair(dex_id, quote, price, liq, mc=None, vol24=0.0, buys=10, sells=10, addr=""):
    return {
        "dexId": dex_id,
        "pairAddress": addr,
        "url": "https://example.invalid/%s" % (addr or dex_id),
        "baseToken": {"address": CLAUDIA_MINT, "symbol": "CLAUDIA"},
        "quoteToken": {"symbol": quote, "address": "quote-%s" % quote},
        "priceUsd": str(price),
        "marketCap": mc,
        "liquidity": {"usd": liq},
        "volume": {"h24": vol24, "h1": 0.0},
        "priceChange": {"h1": 0.0, "h24": 0.0},
        "txns": {"h24": {"buys": buys, "sells": sells}},
    }


def poisoned_pairs_payload():
    return {"pairs": [
        _pair("pumpswap", "SOL", 0.006419, 363274.0, mc=6073749.0, vol24=971423.26,
              buys=100, sells=80, addr="Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr"),
        _pair("meteora", "MM", 61.15, 9981379.17, mc=57866649212.0, vol24=9318479.15,
              buys=54, sells=32, addr=MM_POOL),
        _pair("meteora", "SOL", 0.006335, 206623.0, mc=5995337.0, vol24=318264.89,
              addr="4XtavTkbwQpoTiQWswbyvBF3z4Cj5CjjfGGiDMZFk116"),
        _pair("meteora", "USDC", 0.006411, 7130.0, mc=6066892.0, vol24=3842.86,
              addr="ATe287quS14THv5SjdCbXvBhNaPHepoytjdhHCJJ8Syd"),
    ]}


def test_poisoned_exotic_pair_does_not_move_price_mc_or_liquidity(monkeypatch):
    monkeypatch.setattr(token_watch, "_get_json", lambda url, timeout=20: poisoned_pairs_payload())
    dex = token_watch.fetch_dex(CLAUDIA_MINT)

    assert dex["ok"] is True
    # цена — медиана чистых пар, а не $61.15 из битой записи
    assert 0.0063 < dex["price"] < 0.0065
    # ликвидность и объём считаются без экзотической пары
    assert dex["liq"] == 363274.0 + 206623.0 + 7130.0
    assert dex["vol24"] == 971423.26 + 318264.89 + 3842.86
    # MC согласован с показанной ценой, а не $58 млрд
    assert 5_500_000 < dex["mc"] < 7_000_000
    # битая пара вынесена вне расчёта и видна отдельно
    assert dex["clean_pairs"] == 3 and dex["exotic_pairs"] == 1
    assert dex["exotic_liq"] == 9981379.17
    assert dex["exotic_top"]["pair"] == MM_POOL
    assert dex["exotic_top"]["quote"] == "MM" and dex["exotic_top"]["role"] == "base"
    # глубочайшая достоверная пара — pumpswap CLAUDIA/SOL
    assert dex["pool_url"].endswith("Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr")
    assert dex["buys"] == 100 and dex["sells"] == 80


def test_pick_pair_ignores_bogus_price_even_when_liquidity_is_biggest():
    pairs = poisoned_pairs_payload()["pairs"]
    best = token_watch.pick_pair(pairs)
    assert best["pairAddress"] == SOL_POOL  # настоящий SOL-пул, не битая запись на $9.98 млн
    clean, exotic = token_watch.split_pairs(pairs)
    assert len(clean) == 3 and len(exotic) == 1


def test_poisoned_history_is_pruned_and_previous_tick_does_not_fire_alert(monkeypatch, capsys):
    """Отравленные тики (накопленные до фикса) не должны выдать «падение цены»
    на возврате к достоверной цифре; история чистится, база пересчитывается."""
    mint = CLAUDIA_MINT
    dex_clean = {
        "ok": True, "price": 0.006411, "mc": 6_066_892, "liq": 577_027.0,
        "vol24": 1_293_531.0, "vol1h": 0.0, "chg_1h": 0.0, "chg_24h": 0.0,
        "buys": 100, "sells": 80, "ratio": 1.25, "pairs": 4, "clean_pairs": 3,
        "exotic_pairs": 1, "exotic_liq": 9_981_379.17, "exotic_top": None,
        "dexes": 2, "pool_url": "https://example.invalid/sol",
    }
    snapshots = [
        {"ts": "2026-11-18T15:15:00+00:00", "price": 0.007443, "liq": 620_000.0,
         "vol24": 2436052.46, "pairs": 30},
        {"ts": "2026-11-19T13:00:00+00:00", "price": 59.58, "liq": 10445970.46,
         "vol24": 3835146.48, "pairs": 30},
        {"ts": "2026-11-19T15:00:00+00:00", "price": 60.55, "liq": 10557378.10,
         "vol24": 10203483.17, "pairs": 30},
    ]
    state = {"tokens": {mint: {
        "snapshots": snapshots,
        "last_alert": {},
        "metric_version": token_watch.METRIC_VERSION,
        "announced": "2026-11-18T06:43:56+05:00",
        "authorities": {"mint_authority": None, "freeze_authority": None, "decimals": 6},
        "last_price": 60.55,
        "last_liq": 10557378.10,
    }}}
    monkeypatch.setattr(token_watch, "fetch_dex", lambda m: dex_clean)
    monkeypatch.setattr(token_watch, "fetch_supply", lambda m: 946_213_969.889905)

    messages = token_watch.handle_token(token_watch.TOKENS[0], state)
    err = capsys.readouterr().err

    assert not any("ЦЕНЫ" in m for m in messages), messages
    assert not any("ЛИКВИДНОСТЬ УХОДИТ" in m for m in messages), messages
    assert "аномалия источника" in err and "убрано 2 тиков" in err
    token_state = state["tokens"][mint]
    assert [s["price"] for s in token_state["snapshots"]] == [0.007443, 0.006411]
    assert token_state["last_price"] == 0.006411


def test_legacy_state_without_metric_version_restarts_series(monkeypatch, capsys):
    """Состояние до фикса: ликвидность считалась по всем парам (включая битую),
    её нельзя сравнивать с новой — серия начинается заново, истории-алертов нет."""
    mint = CLAUDIA_MINT
    dex_clean = {
        "ok": True, "price": 0.006411, "mc": 6_066_892, "liq": 577_027.0,
        "vol24": 1_293_531.0, "vol1h": 0.0, "chg_1h": 0.0, "chg_24h": 0.0,
        "buys": 100, "sells": 80, "ratio": 1.25, "pairs": 4, "clean_pairs": 3,
        "exotic_pairs": 0, "exotic_liq": 0.0, "exotic_top": None,
        "dexes": 2, "pool_url": "https://example.invalid/sol",
    }
    state = {"tokens": {mint: {
        "snapshots": [
            {"ts": "2026-11-18T15:15:00+00:00", "price": 0.007443, "liq": 706952.28,
             "vol24": 2436052.46, "pairs": 30},
            {"ts": "2026-11-19T15:00:00+00:00", "price": 60.55, "liq": 10557378.10,
             "vol24": 10203483.17, "pairs": 30},
        ],
        "last_alert": {},
        "announced": "2026-11-18T06:43:56+05:00",
        "authorities": {"mint_authority": None, "freeze_authority": None, "decimals": 6},
        "last_price": 60.55, "last_liq": 10557378.10,
    }}}
    monkeypatch.setattr(token_watch, "fetch_dex", lambda m: dex_clean)
    monkeypatch.setattr(token_watch, "fetch_supply", lambda m: 946_213_969.889905)

    messages = token_watch.handle_token(token_watch.TOKENS[0], state)
    err = capsys.readouterr().err

    assert "методика расчёта" in err and "серия начата заново" in err
    assert not any("ЛИКВИДНОСТЬ УХОДИТ" in m or "ЦЕНЫ" in m for m in messages), messages
    token_state = state["tokens"][mint]
    assert [s["price"] for s in token_state["snapshots"]] == [0.006411]
    assert token_state["metric_version"] == token_watch.METRIC_VERSION
    # повторный тик уже на новой методике — серия не сбрасывается
    again = token_watch.handle_token(token_watch.TOKENS[0], state)
    assert "серия начата заново" not in capsys.readouterr().err
    assert len(state["tokens"][mint]["snapshots"]) == 2
    assert isinstance(again, list)


def test_exotic_pair_is_reported_once_per_pair(monkeypatch):
    mint = CLAUDIA_MINT
    top = {"pair": MM_POOL, "dex": "meteora", "quote": "MM", "role": "base",
           "price": 61.15, "liq": 9_981_379.17, "vol24": 9_318_479.15,
           "url": "https://example.invalid/mm"}
    dex = {
        "ok": True, "price": 0.006411, "mc": 6_066_892, "liq": 577_027.0,
        "vol24": 1_293_531.0, "vol1h": 0.0, "chg_1h": 0.0, "chg_24h": 0.0,
        "buys": 100, "sells": 80, "ratio": 1.25, "pairs": 4, "clean_pairs": 3,
        "exotic_pairs": 1, "exotic_liq": 9_981_379.17, "exotic_top": top,
        "dexes": 2, "pool_url": "https://example.invalid/sol",
    }
    state = {"tokens": {mint: {
        "snapshots": [], "last_alert": {},
        "announced": "2026-11-18T06:43:56+05:00",
        "authorities": {"mint_authority": None, "freeze_authority": None, "decimals": 6},
    }}}
    monkeypatch.setattr(token_watch, "fetch_dex", lambda m: dex)
    monkeypatch.setattr(token_watch, "fetch_supply", lambda m: 946_213_969.889905)

    first = [m for m in token_watch.handle_token(token_watch.TOKENS[0], state) if "ПАРА ВНЕ РАСЧЁТА" in m]
    assert len(first) == 1
    assert MM_POOL in first[0] and "$61.15" in first[0] and "расхождение ×" in first[0]

    second = [m for m in token_watch.handle_token(token_watch.TOKENS[0], state) if "ПАРА ВНЕ РАСЧЁТА" in m]
    assert second == []


def test_burnie_best_pair_skips_bogus_usd_record():
    """Тот же отбор в BURNIE-контуре: `_best_pair` читается из источника без импорта
    тяжёлых зависимостей скрипта."""
    import ast
    import typing

    src = (Path(__file__).parents[1] / "burnie_sentiment_tracker.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    consts = [n for n in tree.body
              if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in
              ("VALID_QUOTE_SYMBOLS", "PAIR_PRICE_SPREAD_X")]
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_best_pair"]
    assert consts and funcs, "не найдены VALID_QUOTE_SYMBOLS/PAIR_PRICE_SPREAD_X/_best_pair"
    ns = {"Any": typing.Any}
    exec(compile(ast.Module(body=consts + funcs, type_ignores=[]), "<best_pair>", "exec"), ns)

    pairs = [
        {"dexId": "pumpswap", "pairAddress": "Fe7bpDYCs", "priceUsd": "0.0004619",
         "liquidity": {"usd": 121116.0},
         "baseToken": {"address": "CGEDT9QZ"}, "quoteToken": {"symbol": "SOL"}},
        {"dexId": "meteora", "pairAddress": MM_POOL, "priceUsd": "61.15",
         "liquidity": {"usd": 9981379.17},
         "baseToken": {"address": "CGEDT9QZ"}, "quoteToken": {"symbol": "MM"}},
        {"dexId": "meteora", "pairAddress": "4XtavTkb", "priceUsd": "0.0004623",
         "liquidity": {"usd": 20000.0},
         "baseToken": {"address": "CGEDT9QZ"}, "quoteToken": {"symbol": "USDC"}},
    ]
    assert ns["_best_pair"](pairs)["pairAddress"] == "Fe7bpDYCs"
    # если чистых пар нет вовсе — ведём себя как раньше (самая ликвидная из всех)
    exotic_only = [p for p in pairs if p["quoteToken"]["symbol"] == "MM"]
    assert ns["_best_pair"](exotic_only)["pairAddress"] == MM_POOL


# ── 03.12.2026: сигналы разгона (VOLUME_WATCH) ──────────────────────────────
# Основание — исследование истории: 3 997 пятиминутных свечей JOB (13,3 дня,
# 7 разгонов ≥+20%/час) и 2 998 свечей CLAUDIA (10,4 дня, 3 разгона).
# Прежнее правило «≥10× медианы И плоская цена» на JOB дало 6 срабатываний,
# ни одно не дало +15% за 2 ч (медиана +3,5%, просадка −8,9%): оно ловило
# разгрузку после движения. Запал (≥3× и свеча ≥+2,5%) накрыл 7 из 7 разгонов,
# медиана хода +8,9% за 2 ч при медианной просадке −6,4%.

# Реальные свечи JOB 02.12.2026 (GeckoTerminal, пул HAUVBm…x4C8).
JOB_1930_2005 = [
    (0.003998, 6_184),   # 19:30  +8,47% — начало тихого набора
    (0.004153, 6_001),   # 19:35
    (0.004242, 4_562),   # 19:40
    (0.004352, 5_026),   # 19:45
    (0.004423, 2_884),   # 19:50
    (0.004474, 4_418),   # 19:55
    (0.004498, 3_077),   # 20:00
    (0.004648, 16_821),  # 20:05  ЗАПАЛ: ×4,15 к медиане, +3,33%
]


def tail_last_price(tail, default):
    return tail[-1][0] if tail else default


def candles(flat_vol=4_054.0, flat_price=0.003700, n=288, tail=None,
            in_progress_vol=0.0, in_progress_price=None):
    """Плоская история суток (медиана 4 054 — как у JOB до разгона) + хвост."""
    out = []
    ts = 1_760_000_000
    for i in range(n):
        out.append((ts + i * 300, flat_price, flat_vol))
    for i, (price, vol) in enumerate(tail or []):
        out.append((ts + (n + i) * 300, price, vol))
    out.append((ts + (n + len(tail or [])) * 300,
                in_progress_price or tail_last_price(tail, flat_price),
                in_progress_vol))
    return out


# ── ЗАПАЛ ────────────────────────────────────────────────────────────────────
def test_ignition_catches_job_2005_candle():
    sig = token_watch.ignition_signal(candles(tail=JOB_1930_2005))
    assert sig is not None
    assert abs(sig["chg_pct"] - 3.33) < 0.05
    assert sig["x"] > 4.0
    assert sig["close"] == 0.004648


def test_ignition_ignores_next_candle_below_bar():
    # 20:10: объём 10 404 (×2,6) при +6,49% — это уже продолжение, не запал
    sig = token_watch.ignition_signal(candles(tail=JOB_1930_2005 + [(0.004950, 10_404)]))
    assert sig is None


def test_ignition_needs_price_move():
    # объём ×20, но цена не сдвинулась — это не запал (раньше такое ловили)
    sig = token_watch.ignition_signal(candles(tail=[(0.003700, 81_000)]))
    assert sig is None


def test_ignition_ignores_unfinished_candle():
    sig = token_watch.ignition_signal(candles(in_progress_vol=5_000_000.0))
    assert sig is None


def test_ignition_needs_history():
    assert token_watch.ignition_signal(candles(n=5, tail=[(0.0040, 20_000)])) is None


# ── ТИХИЙ НАБОР ──────────────────────────────────────────────────────────────
QUIET_TAIL = [
    (0.003776, 5_452),
    (0.003771, 3_709),
    (0.003744, 2_746),
    (0.003685, 4_060),
    (0.003998, 6_184),
    (0.004153, 6_001),   # 30 мин: +11,8% при объёме 1,16× медианы
]


def test_quiet_accum_catches_job_pre_pump():
    sig = token_watch.quiet_accum_signal(
        candles(flat_price=0.003713, tail=QUIET_TAIL))
    assert sig is not None
    assert abs(sig["chg_pct"] - 11.8) < 0.2
    assert 0.8 <= sig["ratio"] <= 2.5


def test_quiet_accum_ignores_volume_spike():
    # тот же рост, но объём уже 8× медианы — это запал, а не тихий набор
    tail = [(0.003780, 32_000), (0.003850, 33_000), (0.003920, 31_000),
            (0.004000, 34_000), (0.004080, 32_000), (0.004160, 35_000)]
    assert token_watch.quiet_accum_signal(candles(flat_price=0.003713, tail=tail)) is None


def test_quiet_accum_needs_move():
    tail = [(0.003720, 4_000)] * 6
    assert token_watch.quiet_accum_signal(candles(flat_price=0.003713, tail=tail)) is None


# ── АНОМАЛИЯ ─────────────────────────────────────────────────────────────────
def test_volume_anomaly_reports_dump_as_well_as_pump():
    # 03.12: требование «плоской цены» снято — слив на объёме теперь виден
    sig = token_watch.volume_anomaly_signal(candles(tail=[(0.003400, 120_000)]))
    assert sig is not None
    assert sig["chg_pct"] < -5


def test_volume_anomaly_ignores_fifteen_times():
    # 15× — ниже порога 20×: на истории CLAUDIA такие свечи шли почти каждый час
    assert token_watch.volume_anomaly_signal(candles(tail=[(0.003700, 60_000)])) is None


def test_signals_ignore_dead_token_with_tiny_dollars():
    # BURNIE 03.12 02:00: медиана $9 за 5 мин, «всплеск» $94 = ×10 к медиане —
    # старое правило прислало это в чат; в деньгах сигнала нет
    dead = candles(flat_vol=9.0, flat_price=0.000579,
                   tail=[(0.000600, 94.0)])
    assert token_watch.ignition_signal(dead) is None
    assert token_watch.volume_anomaly_signal(dead) is None
    assert token_watch.quiet_accum_signal(dead) is None


def test_x_times_grammar():
    assert token_watch._x_times(12.4) == "в 12 раз"
    assert token_watch._x_times(3.0) == "в 3 раза"
    assert token_watch._x_times(22.2) == "в 22 раза"
    assert token_watch._x_times(13.0) == "в 13 раз"
    assert token_watch._x_times(21.6) == "в 22 раза"


# ── обработчик ───────────────────────────────────────────────────────────────
def test_handle_volume_alerts_prefers_ignition(monkeypatch):
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL1", "mc": 5_000_000, "liq": 250_000,
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles",
                        lambda pool: candles(tail=JOB_1930_2005))
    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: [])
    state = {}
    msgs = token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], state)
    assert len(msgs) == 1
    assert "ЗАПАЛ: CLAUDIA" in msgs[0]
    assert "медианы суток" in msgs[0] and "$0.004648" in msgs[0]
    assert "просадка" in msgs[0]          # честная оговорка про риск
    # повторный тик в пределах кулдауна — тишина
    assert token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], state) == []
    assert state["volume_watch"][token_watch.VOLUME_WATCH[0]["mint"]]["pool"] == "POOL1"


def test_handle_volume_alerts_reports_quiet_accum(monkeypatch):
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL2",
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles",
                        lambda pool: candles(flat_price=0.003713, tail=QUIET_TAIL))
    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: [])
    msgs = token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], {})
    assert len(msgs) == 1
    assert "ТИХИЙ НАБОР: CLAUDIA" in msgs[0]
    assert "за 30 минут" in msgs[0]


def test_handle_volume_alerts_is_silent_when_source_is_down(monkeypatch):
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {"ok": False})
    assert token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], {}) == []


def test_main_caps_volume_alerts(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(token_watch, "STATE_PATH", tmp_path / "token_watch_state.json")
    monkeypatch.setattr(token_watch, "TOKENS", [])
    monkeypatch.setattr(token_watch, "VOLUME_WATCH", [
        {"symbol": "T%d" % i, "mint": "mint%d" % i} for i in range(4)
    ])
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL-%s" % mint,
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles",
                        lambda pool: candles(tail=JOB_1930_2005))

    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: [])

    assert token_watch.main() == 0
    captured = capsys.readouterr()
    assert captured.out.count("ЗАПАЛ") == token_watch.VOL_ALERTS_MAX_PER_RUN == 3
    assert "отправляю первые 3" in captured.err

# ── возраст токена: молодому не верим про «средний час» ─────────────────────
def test_history_age_reads_pool_creation_time():
    import time as _time
    now_ms = int(_time.time() * 1000)
    fresh = {"created_ms": now_ms - 45 * 60 * 1000}          # 45 минут
    old = {"created_ms": now_ms - 3 * 24 * 3600 * 1000}      # 3 суток
    age_fresh = token_watch._age_h(fresh)
    age_old = token_watch._age_h(old)
    assert age_fresh is not None and age_fresh < token_watch.MIN_HISTORY_H
    assert age_old is not None and age_old > token_watch.MIN_HISTORY_H
    assert token_watch._age_h({}) is None                    # биржа не сказала — не блокируем


# ── честный период сравнения у молодого токена (MARS, 03.12.2026) ───────────
def test_period_label_uses_reference_age():
    """Подпись периода — по фактическому возрасту опорного тика."""
    now = datetime.now(timezone.utc)

    def snap(h):
        return {"ts": (now - timedelta(hours=h)).isoformat()}

    assert token_watch._period_label(snap(55 / 60.0), now) == "55 мин"
    assert token_watch._period_label(snap(1.0), now) == "60 мин"
    assert token_watch._period_label(snap(6.2), now) == "6,2 ч"
    assert token_watch._period_label(snap(24.1), now) == "сутки"
    assert token_watch._period_label(None, now) is None


def test_young_token_does_not_claim_24h_history(monkeypatch):
    """У токена 55 мин истории: сравнение идёт с первым тиком, и отчёт обязан
    называть этот период «55 мин», а не «сутки назад» (случай MARS 03.12)."""
    mint = token_watch.TOKENS[0]["mint"]
    now = datetime.now(timezone.utc)
    first_ts = (now - timedelta(minutes=55)).isoformat()
    dex_live = {
        "ok": True, "price": 0.00047, "mc": 470_000.0, "liq": 52_874.0,
        "vol24": 1_785_631.0, "vol1h": 0.0, "chg_1h": 0.0, "chg_24h": 0.0,
        "buys": 100, "sells": 80, "ratio": 1.25, "pairs": 3, "clean_pairs": 3,
        "exotic_pairs": 0, "exotic_liq": 0.0, "exotic_top": None,
        "dexes": 1, "pool_url": "https://example.invalid/mars",
        "created_ms": int((now - timedelta(hours=2)).timestamp() * 1000),
    }
    state = {"tokens": {mint: {
        "snapshots": [{"ts": first_ts, "price": 0.00076, "liq": 64_590.0,
                       "vol24": 1_715_930.0, "pairs": 3}],
        "last_alert": {},
        "metric_version": token_watch.METRIC_VERSION,
        "announced": "2026-12-03T04:45:00+05:00",
        "authorities": {"mint_authority": None, "freeze_authority": None, "decimals": 6},
        "last_price": 0.00076, "last_liq": 64_590.0,
    }}}
    monkeypatch.setattr(token_watch, "fetch_dex", lambda m: dex_live)
    monkeypatch.setattr(token_watch, "fetch_supply", lambda m: None)

    messages = token_watch.handle_token(token_watch.TOKENS[0], state)
    text = "\n".join(messages)

    assert "ЛИКВИДНОСТЬ УХОДИТ" in text, text
    assert "55 мин назад" in text, text
    assert "От максимума за 55 мин наблюдения" in text, text
    assert "за 55 мин" in text, text
    assert "сутки назад" not in text, text
    assert "От суточного максимума" not in text, text


# ── бот-ферма: накрутка объёма (03.12.2026, разбор MARS) ─────────────────────
# MARS: 300 сделок за 70 с, 76 кошельков, 96% из них повторяются через минуту,
# 98% сделок дешевле $1, боты держат 0 токенов. Розница так не торгует.
def ring_trades(n=300, span_s=70.0, wallets=76, dust_pct=98, start=1_796_284_800):
    out = []
    for i in range(n):
        moment = datetime.fromtimestamp(start + i * span_s / n, timezone.utc)
        usd = 0.05 if (i % 100) < dust_pct else 50.0
        out.append((moment.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "W%03d" % (i % wallets), usd, "buy"))
    return out


def test_farm_signature_flags_bot_ring():
    sig = token_watch.farm_signature(ring_trades())
    assert sig["ok"] is True
    assert sig["flagged"] is True
    assert sig["n"] == 300
    assert sig["tps"] > 4.0                 # 300 сделок за 70 секунд
    assert sig["dust_pct"] >= 90.0          # почти всё — пыль
    assert sig["wallets_n"] == 76           # и всего 76 кошельков
    assert sig["tpw"] > 3.5                 # 3,9 сделки на кошелёк


def test_farm_signature_ignores_slow_trading():
    # те же 300 сделок, но за 10 минут — 0,5/с: это уже похоже на живой рынок
    sig = token_watch.farm_signature(ring_trades(span_s=600.0))
    assert sig["ok"] is True
    assert sig["flagged"] is False


def test_farm_signature_ignores_normal_trade_sizes():
    sig = token_watch.farm_signature(ring_trades(dust_pct=10))
    assert sig["flagged"] is False


def test_farm_signature_ignores_one_trade_per_wallet():
    # 300 сделок от 300 разных кошельков — это уже похоже на живой рынок
    sig = token_watch.farm_signature(ring_trades(wallets=300))
    assert sig["wallets_n"] == 300
    assert sig["tpw"] == 1.0
    assert sig["flagged"] is False


def test_farm_signature_needs_enough_trades():
    sig = token_watch.farm_signature(ring_trades(n=40))
    assert sig["ok"] is False


def test_handle_volume_alerts_reports_bot_farm(monkeypatch):
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL3", "tx5": 900,   # 3 сделки/с — повод проверить
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles", lambda pool: candles())
    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: ring_trades())
    state = {}

    msgs = token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], state)
    assert len(msgs) == 1
    assert "БОТ-ФЕРМА: CLAUDIA" in msgs[0]
    assert "в секунду" in msgs[0]
    assert "дешевле $1" in msgs[0]
    assert "Не вход" in msgs[0]
    # состояние запомнило кошельков — следующий тик сравнит их
    farm = state["volume_watch"][token_watch.VOLUME_WATCH[0]["mint"]]["farm"]
    assert farm["n"] == 300 and farm["wallets_n"] == 76 and farm["tpw"] > 3.5
    # повторный тик в пределах 12 ч — тишина
    assert token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], state) == []


def test_handle_volume_alerts_is_silent_without_trade_data(monkeypatch):
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL4", "tx5": 900,
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles", lambda pool: candles())
    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: [])
    assert token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], {}) == []


def test_farm_alert_does_not_depend_on_candles(monkeypatch):
    # GeckoTerminal может отдать сделки, но не свечи: ферму всё равно показываем
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL5", "tx5": 900,
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles", lambda pool: [])
    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: ring_trades())
    msgs = token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], {})
    assert len(msgs) == 1 and "БОТ-ФЕРМА" in msgs[0]


def test_farm_check_skips_geckoterminal_when_tempo_is_low(monkeypatch):
    # 30 сделок за 5 минут = 0,1/с — фермы быть не может, лишний запрос не нужен
    calls = []
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL6", "tx5": 30,
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles", lambda pool: candles())
    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: calls.append(pool) or [])
    assert token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], {}) == []
    assert calls == []


def test_farm_alert_shows_wallet_concentration(monkeypatch):
    monkeypatch.setattr(token_watch, "fetch_dex", lambda mint: {
        **dex_data(), "pool_address": "POOL7", "tx5": 900,
    })
    monkeypatch.setattr(token_watch, "fetch_5m_candles", lambda pool: candles())
    monkeypatch.setattr(token_watch, "fetch_pool_trades", lambda pool: ring_trades())
    msgs = token_watch.handle_volume_alerts(token_watch.VOLUME_WATCH[0], {})
    assert len(msgs) == 1
    assert "кошельков" in msgs[0] and "сделки на кошелёк" in msgs[0]


def test_main_checks_busiest_token_first(monkeypatch):
    # GeckoTerminal лимитирует: первым должен идти токен с самым высоким темпом
    calls = []
    busiest = token_watch.VOLUME_WATCH[-1]["symbol"]
    monkeypatch.setattr(token_watch, "handle_token", lambda cfg, state: [])
    monkeypatch.setattr(token_watch, "maybe_digest", lambda cfg, state: [])
    monkeypatch.setattr(token_watch, "handle_volume_alerts",
                        lambda cfg, state: calls.append(cfg["symbol"]) or [])
    monkeypatch.setattr(token_watch, "load_state", lambda: {
        "volume_watch": {token_watch.VOLUME_WATCH[-1]["mint"]: {"tx5": 5.0}},
    })
    monkeypatch.setattr(token_watch, "save_state", lambda state: True)
    assert token_watch.main() == 0
    assert calls[0] == busiest and len(calls) == len(token_watch.VOLUME_WATCH)
