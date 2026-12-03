"""Тесты вотча DEX-витрин (02.12.2026): отбор, дедуп, капы, тишина.

Смысл контура — видеть токен ДО разгона, но без спама: нанокапы и «витрины без
денег» отсекаются порогами, каждая запись сообщается один раз за 24 ч, и не чаще
одного сообщения в час.
"""

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "dex_trend_watch.py"
SPEC = importlib.util.spec_from_file_location("dex_trend_watch", MODULE_PATH)
dtw = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(dtw)


def gt(name, address, age_h=5.0, liq=200_000.0, vol=1_500_000.0, txns=2_000,
       mc=1_500_000.0, chg=25.0, traders=None):
    created = datetime.now(timezone.utc) - timedelta(hours=age_h)
    tx = {"buys": txns // 2, "sells": txns - txns // 2}
    if traders is not None:
        tx["unique_traders"] = traders
    return {"id": "solana_%s" % address, "type": "pool", "attributes": {
        "name": name,
        "address": address,
        "pool_created_at": created.isoformat(),
        "base_token_price_usd": "0.001",
        "market_cap_usd": str(mc),
        "fdv_usd": str(mc),
        "reserve_in_usd": str(liq),
        "volume_usd": {"h24": str(vol), "h1": "1000"},
        "transactions": {"h24": tx},
        "price_change_percentage": {"h24": str(chg)},
    }}


def test_pool_row_normalizes_geckoterminal_entry():
    row = dtw.pool_row(gt("PEPE / SOL", "poolA", txns=2_001, chg=-12.5), datetime.now(timezone.utc))
    assert row["symbol"] == "PEPE"
    assert row["pool"] == "poolA"
    assert row["txns24"] == 2_001
    assert row["liq"] == 200_000.0 and row["vol24"] == 1_500_000.0
    assert row["chg24"] == -12.5
    assert 4.9 < row["age_h"] < 5.1


def test_pool_row_without_address_is_skipped():
    assert dtw.pool_row({"attributes": {"name": "X / SOL"}}, datetime.now(timezone.utc)) is None


def test_trending_filters_require_real_money():
    now = datetime.now(timezone.utc)
    good = dtw.pool_row(gt("AAA / SOL", "pool1"), now)
    assert dtw.accept_trending(good)

    thin = dtw.pool_row(gt("BBB / SOL", "pool2", liq=59_000.0), now)
    assert not dtw.accept_trending(thin)

    quiet = dtw.pool_row(gt("CCC / SOL", "pool3", vol=299_000.0), now)
    assert not dtw.accept_trending(quiet)

    # малая капа с живой ликвидностью $70 тыс. и объёмом $1,2 млн проходит —
    # пороги опущены 03.12 вместе с потолком капы $3 млн
    small_cap = dtw.pool_row(gt("W / SOL", "pool6", mc=620_000.0, liq=70_000.0,
                                vol=1_200_000.0, txns=8_100), now)
    assert dtw.accept_trending(small_cap)

    illiquid_trades = dtw.pool_row(gt("DDD / SOL", "pool4", txns=1_499), now)
    assert not dtw.accept_trending(illiquid_trades)

    brand_new = dtw.pool_row(gt("EEE / SOL", "pool5", age_h=0.5), now)
    assert not dtw.accept_trending(brand_new)   # младше 2 ч — ещё не тренд


def test_new_pool_filters():
    now = datetime.now(timezone.utc)
    assert dtw.accept_new(dtw.pool_row(gt("F / SOL", "p1", age_h=3.0, liq=70_000.0,
                                         vol=350_000.0), now))
    assert not dtw.accept_new(dtw.pool_row(gt("G / SOL", "p2", age_h=30.0), now))
    assert not dtw.accept_new(dtw.pool_row(gt("H / SOL", "p3", liq=50_000.0,
                                              vol=350_000.0), now))
    assert not dtw.accept_new(dtw.pool_row(gt("I / SOL", "p4", vol=100_000.0), now))


# ── антискам: EXEN 03.12.2026 (пул 6 минут, 18 сделок, +587 657%) ────────────
def test_new_pool_rejects_seconds_old_pool():
    now = datetime.now(timezone.utc)
    assert not dtw.accept_new(dtw.pool_row(gt("X / SOL", "young", age_h=0.1), now))
    assert dtw.accept_new(dtw.pool_row(gt("X / SOL", "mature", age_h=0.6), now))


def test_new_pool_rejects_thin_trading():
    now = datetime.now(timezone.utc)
    assert not dtw.accept_new(dtw.pool_row(gt("X / SOL", "thin", txns=18), now))
    assert dtw.accept_new(dtw.pool_row(gt("X / SOL", "ok", txns=60), now))


def test_new_pool_rejects_few_traders():
    now = datetime.now(timezone.utc)
    few = dtw.pool_row(gt("X / SOL", "few", txns=200, traders=12), now)
    ok = dtw.pool_row(gt("X / SOL", "many", txns=200, traders=40), now)
    assert not dtw.accept_new(few)
    assert dtw.accept_new(ok)
    # биржа не отдала число трейдеров — проверку не применяем
    assert dtw.accept_new(dtw.pool_row(gt("X / SOL", "unknown", txns=200), now))


def test_new_pool_rejects_parabolic_move():
    now = datetime.now(timezone.utc)
    pump = dtw.pool_row(gt("X / SOL", "pump", chg=587_657.0), now)
    calm = dtw.pool_row(gt("X / SOL", "calm", chg=250.0), now)
    assert not dtw.accept_new(pump)      # уже разогнан — вход поздний
    assert dtw.accept_new(calm)


def test_exen_like_pool_is_rejected():
    """Реальные атрибуты EXEN 03.12 00:31 UTC: пул 6 мин, 18 сделок, +587 657%."""
    now = datetime.now(timezone.utc)
    row = dtw.pool_row(gt("EXEN / SOL", "Ekk8EbBdA29ZmN44j8Hc1adTaXTxBj1EnZxbC5TJX6yZ",
                          age_h=0.1, liq=927_198.0, vol=460_317.0, txns=18,
                          chg=587_657.0, traders=10), now)
    assert row["traders24"] == 10
    assert not dtw.accept_new(row)


def test_format_digest_shows_minutes_and_traders():
    now = datetime.now(timezone.utc)
    row = dtw.pool_row(gt("FRESH / SOL", "fresh1", age_h=0.5, liq=120_000.0,
                          vol=400_000.0, txns=120, traders=55), now)
    row["source"] = "новый пул"
    text = dtw.format_digest([row])
    assert "возраст 30 мин" in text
    assert "трейдеров 55" in text
    assert "разводка" in text


def test_prune_seen_drops_entries_older_than_ttl():
    now = datetime.now(timezone.utc)
    fresh = (now - timedelta(hours=2)).isoformat()
    stale = (now - timedelta(hours=dtw.SEEN_TTL_H + 1)).isoformat()
    kept = dtw.prune_seen({"a": fresh, "b": stale, "c": "мусор"}, now)
    assert set(kept) == {"a"}


def test_collect_skips_seen_and_rejected():
    now = datetime.now(timezone.utc)
    rows = [gt("OK / SOL", "keep"), gt("OK / SOL", "already"), gt("THIN / SOL", "thin", liq=1.0)]
    out = dtw.collect(rows, dtw.accept_trending, {"already": now.isoformat()}, "тренды")
    assert [r["pool"] for r in out] == ["keep"]
    assert out[0]["source"] == "тренды"


def test_format_digest_has_count_numbers_and_link():
    now = datetime.now(timezone.utc)
    row = dtw.pool_row(gt("MOON / SOL", "poolXYZ", liq=250_000.0, vol=1_500_000.0,
                          txns=2_500, mc=8_000_000.0, chg=42.0), now)
    row["source"] = "тренды"
    text = dtw.format_digest([row])
    assert text.startswith("🛰 НОВОЕ В DEX-ВИТРИНАХ (Solana): 1")
    assert "MOON" in text
    assert "$250.0 тыс." in text and "$1.50 млн" in text
    assert "+42% за 24ч" in text
    assert "https://dexscreener.com/solana/poolXYZ" in text
    assert "не рекомендация входа" in text


def test_rank_rows_prefers_trend_movers_over_giants():
    trends = [
        {"pool": "giant", "source": "тренды", "vol24": 50_000_000.0, "chg24": 5.0},
        {"pool": "mover", "source": "тренды", "vol24": 1_660_000.0, "chg24": 84.0},
        {"pool": "faller", "source": "тренды", "vol24": 3_000_000.0, "chg24": -40.0},
    ]
    news = [{"pool": "fresh", "source": "новый пул", "vol24": 400_000.0, "chg24": 900.0}]
    ordered = [r["pool"] for r in dtw.rank_rows(trends + news)]
    assert ordered[0] == "mover"           # +84% обходит гиганта с $50 млн объёма
    assert ordered.index("giant") < ordered.index("faller")
    assert ordered[-1] == "fresh"          # новые пулы идут после трендов


def test_pick_digest_reserves_slots_for_new_pools():
    trends = [{"pool": "t%d" % i, "source": "тренды", "vol24": 10 - i} for i in range(5)]
    news = [{"pool": "n%d" % i, "source": "новый пул", "vol24": 5 - i} for i in range(3)]
    picked = dtw.pick_digest(trends + news)
    assert len(picked) == dtw.MAX_ITEMS == 5
    assert [r["pool"] for r in picked][:dtw.TREND_SLOTS] == ["t0", "t1", "t2"]
    assert [r["pool"] for r in picked][dtw.TREND_SLOTS:] == ["n0", "n1"]


def test_pick_digest_fills_from_trends_when_no_new_pools():
    trends = [{"pool": "t%d" % i, "source": "тренды", "vol24": 9 - i} for i in range(7)]
    picked = dtw.pick_digest(trends)
    assert [r["pool"] for r in picked] == ["t0", "t1", "t2", "t3", "t4"]


def test_main_reports_once_then_goes_quiet(monkeypatch, tmp_path, capsys):
    state_path = tmp_path / "dex_trend_state.json"
    monkeypatch.setattr(dtw, "STATE_PATH", state_path)
    trending = {"data": [gt("MOON / SOL", "pool1")]}
    monkeypatch.setattr(dtw, "_get_json", lambda url, timeout=25: trending
                        if "trending" in url else {"data": []})

    assert dtw.main() == 0
    out = capsys.readouterr().out
    assert "MOON" in out and "pool1" in out
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert "pool1" in saved["seen"] and saved["last_digest"]

    # тот же пул на следующем тике — уже сообщён
    assert dtw.main() == 0
    assert capsys.readouterr().out == ""


def test_main_respects_hourly_cooldown_but_remembers_new_pools(monkeypatch, tmp_path, capsys):
    state_path = tmp_path / "dex_trend_state.json"
    monkeypatch.setattr(dtw, "STATE_PATH", state_path)
    now = datetime.now(timezone.utc)
    state_path.write_text(json.dumps({
        "seen": {"old": now.isoformat()},
        "last_digest": now.isoformat(),   # сообщение только что ушло
    }), encoding="utf-8")
    monkeypatch.setattr(dtw, "_get_json",
                        lambda url, timeout=25: {"data": [gt("NEW / SOL", "pool2")]}
                        if "trending" in url else {"data": []})

    assert dtw.main() == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "кулдаун" in captured.err
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    # находка не списана, а отложена: уйдёт следующим тиком, когда пауза кончится
    assert "pool2" not in saved["seen"]
    assert [item["row"]["pool"] for item in saved["pending"]] == ["pool2"]
    # и уходит ровно один раз: на следующем тике кулдаун уже истёк
    state_path.write_text(json.dumps({"seen": saved["seen"], "pending": saved["pending"],
                                      "last_digest": (now - timedelta(minutes=61)).isoformat()}),
                          encoding="utf-8")
    assert dtw.main() == 0
    sent = capsys.readouterr().out
    assert "NEW" in sent
    saved2 = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved2["pending"] == [] and "pool2" in saved2["seen"]


def test_main_is_silent_when_venues_are_down(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(dtw, "STATE_PATH", tmp_path / "state.json")

    def boom(url, timeout=25):
        raise OSError("сеть недоступна")

    monkeypatch.setattr(dtw, "_get_json", boom)
    assert dtw.main() == 0
    captured = capsys.readouterr()
    assert captured.out == "" and "недоступна" in captured.err

# ── потолок капитализации (указание владельца 03.12.2026: «не выше 3 млн») ───
def test_cap_above_three_million_is_rejected():
    now = datetime.now(timezone.utc)
    # ровно 3 000 000 — граница включительно, проходит
    edge = dtw.pool_row(gt("EDGE / SOL", "cap1", mc=3_000_000.0), now)
    assert dtw.accept_trending(edge)
    # SI ($18 млн) и Bonk ($186 млн) из сводки 03.12 — больше не проходят
    si = dtw.pool_row(gt("SI / SOL", "cap2", mc=18_010_000.0), now)
    bonk = dtw.pool_row(gt("Bonk / SOL", "cap3", mc=186_460_000.0), now)
    assert not dtw.accept_trending(si)
    assert not dtw.accept_trending(bonk)


def test_cap_above_three_million_is_rejected_for_new_pools():
    now = datetime.now(timezone.utc)
    new_big = dtw.pool_row(gt("NB / SOL", "cap4", age_h=1.0, mc=4_200_000.0,
                              liq=100_000.0, vol=400_000.0, txns=120, traders=45), now)
    assert not dtw.accept_new(new_big)


def test_cap_unknown_is_rejected():
    # без market_cap/fdv условие «не выше 3 млн» проверить нельзя — не показываем
    row = dtw.pool_row(gt("X / SOL", "cap5", mc=0.0), datetime.now(timezone.utc))
    assert row["mc"] == 0.0
    assert not dtw.accept_trending(row)
    assert not dtw.accept_new(row)


# ── капа нового пула: GeckoTerminal не отдаёт, добираем DexScreener ──────────
def _new_pool_row(address, mc=0.0):
    return gt("NB / SOL", address, age_h=2.0, mc=mc, liq=100_000.0,
              vol=400_000.0, txns=200, traders=50)


def test_new_pool_cap_resolved_via_dexscreener(monkeypatch):
    calls = []

    def fake_json(url, timeout=25):
        calls.append(url)
        return {"pairs": [{"marketCap": 1_200_000.0, "fdv": 1_200_000.0}]}

    monkeypatch.setattr(dtw, "_get_json", fake_json)
    state = {}
    rows = [_new_pool_row("poolnb")]
    out = dtw.collect(rows, dtw.accept_new, {}, "новый пул", state)
    assert len(out) == 1 and out[0]["mc"] == 1_200_000.0
    assert calls and "dexscreener" in calls[0]

    # второй тик — из кэша, без сетевого вызова
    calls.clear()
    out2 = dtw.collect(rows, dtw.accept_new, {}, "новый пул", state)
    assert out2 and not calls


def test_new_pool_with_big_resolved_cap_is_hidden(monkeypatch):
    monkeypatch.setattr(dtw, "_get_json",
                        lambda url, timeout=25: {"pairs": [{"marketCap": 9_500_000.0}]})
    rows = [_new_pool_row("poolbig")]
    assert dtw.collect(rows, dtw.accept_new, {}, "новый пул", {}) == []


def test_new_pool_cap_unknown_stays_hidden(monkeypatch):
    # DexScreener не знает пул (или сеть недоступна) — капу проверить нельзя
    def boom(url, timeout=25):
        raise OSError("network down")

    monkeypatch.setattr(dtw, "_get_json", boom)
    rows = [_new_pool_row("poolunknown")]
    assert dtw.collect(rows, dtw.accept_new, {}, "новый пул", {}) == []

# ── кулдаун не съедает находки ───────────────────────────────────────────────
def test_cooldown_keeps_findings_for_next_tick(monkeypatch, tmp_path):
    import json as _json
    now = datetime.now(timezone.utc)
    state_file = tmp_path / "state.json"
    state_file.write_text(_json.dumps({"last_digest": (now - timedelta(minutes=10)).isoformat()}),
                          encoding="utf-8")
    entry = gt("AAA / SOL", "poolcool")

    def fake_json(url, timeout=25):
        return {"data": [entry] if "trending" in url else []}

    monkeypatch.setattr(dtw, "_get_json", fake_json)
    monkeypatch.setattr(dtw, "STATE_PATH", state_file)

    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert dtw.main() == 0
    assert buf.getvalue() == ""                      # в чат ничего не ушло
    saved = _json.loads(state_file.read_text(encoding="utf-8"))
    assert "poolcool" not in (saved.get("seen") or {})   # находка не списана
    assert saved["pending"][0]["row"]["pool"] == "poolcool"   # а отложена

def test_cooldown_tolerates_cron_second_drift():
    now = datetime.now(timezone.utc)
    # крон стартовал на полминуты раньше «ровного часа» — это не повод ждать ещё 15 мин
    assert dtw.cooldown_ok({"last_digest": (now - timedelta(minutes=59, seconds=30)).isoformat()}, now)
    assert not dtw.cooldown_ok({"last_digest": (now - timedelta(minutes=58)).isoformat()}, now)
