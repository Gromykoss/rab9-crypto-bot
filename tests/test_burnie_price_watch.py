"""Тесты контура BURNIE price watch (правка 02.12.2026: скользящие окна 1ч/24ч).

Исторический факт, который закрывают тесты: 22.11 ход BURNIE +24,8% за 16 часов
(0,000578 → 0,000722) прошёл мимо всех 4-часовых тиков, потому что прежняя логика
сравнивала цену с предыдущим запуском (максимум +15,6%), а baseline сдвигался
вместе с ценой. 50 запусков — 0 алертов.
"""

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "burnie_price_watch.py"
SPEC = importlib.util.spec_from_file_location("burnie_price_watch", MODULE_PATH)
bpw = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(bpw)

NOW = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)


def series(pairs):
    """[(часов назад, цена), ...] → сэмплы журнала (по времени вперёд)."""
    return [{"ts": (NOW - timedelta(hours=h)).isoformat(), "price": p}
            for h, p in sorted(pairs, key=lambda x: -x[0])]


def clean_state(**kw):
    st = {"samples": [], "anomaly_ref": None, "cooldown_until": None}
    st.update(kw)
    return st


def test_flat_market_is_silent():
    s = series([(24, 0.000610), (12, 0.000615), (1, 0.000618)])
    kind, info = bpw.decide(clean_state(samples=s), 0.000619, NOW)
    assert kind == "silent" and info is None


def test_2211_burnie_move_fires_now_but_old_baseline_logic_would_not():
    s = series([(24, 0.000578), (20, 0.000588), (16, 0.000679),
                (12, 0.000700), (4, 0.000710)])
    curr = 0.000722
    kind, info = bpw.decide(clean_state(samples=s), curr, NOW)

    assert kind == "alert"
    assert info["label"] == "за сутки"
    assert abs(info["delta"] - 24.9) < 0.2

    # прежняя логика (сравнение с прошлым запуском) на этом же движении молчала
    old_delta = (curr - s[-1]["price"]) / s[-1]["price"] * 100.0
    assert abs(old_delta) < bpw.THRESHOLD_PCT


def test_fast_one_hour_move_fires_hour_window():
    s = series([(24, 0.0070), (2, 0.0071), (1, 0.0070)])
    kind, info = bpw.decide(clean_state(samples=s), 0.0090, NOW)
    assert kind == "alert" and info["label"] == "за час"
    assert abs(info["delta"] - 28.6) < 0.2


def test_fifteen_percent_move_stays_below_threshold():
    s = series([(24, 0.000588), (1, 0.000588)])
    kind, _ = bpw.decide(clean_state(samples=s), 0.000679, NOW)
    assert kind == "silent"   # +15,5% — это ещё не аномалия по решению владельца


def test_no_history_is_silent():
    kind, _ = bpw.decide(clean_state(), 0.000722, NOW)
    assert kind == "silent"


def test_confirmed_on_next_tick_keeps_watching_the_detected_level():
    s = series([(24, 0.000578), (1, 0.000600)])
    st = clean_state(samples=s, anomaly_ref={"price": 0.000722, "ts": NOW.isoformat(),
                                             "label": "за сутки"})
    kind, info = bpw.decide(st, 0.000900, NOW)
    assert kind == "confirmed" and info["label"] == "за сутки"


def test_retrace_is_false_alarm_and_cooldown_blocks_restart():
    s = series([(24, 0.000578), (1, 0.000600)])
    st = clean_state(samples=s, anomaly_ref={"price": 0.000722, "ts": NOW.isoformat(),
                                             "label": "за сутки"})
    kind, _ = bpw.decide(st, 0.000730, NOW)
    assert kind == "false_alarm"

    st["anomaly_ref"] = None
    st["cooldown_until"] = (NOW + timedelta(minutes=bpw.COOLDOWN_FALSE_MIN)).isoformat()
    kind, _ = bpw.decide(st, 0.000900, NOW + timedelta(minutes=5))
    assert kind == "silent"   # одно движение не рассылается по кругу


def test_ref_price_uses_latest_sample_at_or_before_window():
    s = series([(30, 0.0005), (23, 0.0006), (2, 0.0007)])
    assert bpw.ref_price(s, NOW, 24) == 0.0005      # не новее суток назад
    assert bpw.ref_price(s, NOW, 1) == 0.0007       # самый свежий из старше часа
    exact = series([(1, 0.0004), (5, 0.0009)])
    assert bpw.ref_price(exact, NOW, 1) == 0.0004   # ровно час назад — берём его
    assert bpw.ref_price([], NOW, 1) is None


def test_save_state_is_atomic_and_leaves_no_tmp(monkeypatch, tmp_path):
    state_path = tmp_path / "burnie_price_state.json"
    monkeypatch.setattr(bpw, "STATE", str(state_path))
    bpw.save_state({"samples": [], "x": 1})
    assert json.loads(state_path.read_text(encoding="utf-8"))["x"] == 1
    assert not list(tmp_path.glob("*.tmp"))


def test_main_alerts_confirms_then_holds_cooldown(monkeypatch, tmp_path, capsys):
    state_path = tmp_path / "burnie_price_state.json"
    monkeypatch.setattr(bpw, "STATE", str(state_path))
    monkeypatch.setattr(bpw, "run_full_tracker", lambda: "ПОЛНЫЙ ОТЧЁТ BURNIE")

    real_now = datetime.now(timezone.utc)
    state_path.write_text(json.dumps({
        "samples": [
            {"ts": (real_now - timedelta(hours=24)).isoformat(), "price": 0.000578},
            {"ts": (real_now - timedelta(hours=1)).isoformat(), "price": 0.000700},
        ],
        "anomaly_ref": None, "cooldown_until": None,
    }), encoding="utf-8")

    price = {"v": 0.000722}
    monkeypatch.setattr(bpw, "fetch_price", lambda: {
        "ok": True, "price": price["v"], "mc": 1_000_000, "vol": 120_000,
        "chg": 12.5, "buy_ratio": 1.4,
    })

    # тик 1 — пробит порог суточного окна
    assert bpw.main() == 0
    first = capsys.readouterr().out
    assert "🚨 BURNIE — аномалия цены" in first
    assert "за сутки" in first and "$0.000722" in first
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved["anomaly_ref"]["price"] == 0.000722
    assert len(saved["samples"]) == 3

    # тик 2 — цена ушла ещё выше, аномалия подтверждена, приходит полный отчёт
    price["v"] = 0.000900
    assert bpw.main() == 0
    second = capsys.readouterr().out
    assert "✅ BURNIE — аномалия цены подтверждена" in second
    assert "ПОЛНЫЙ ОТЧЁТ BURNIE" in second
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved["anomaly_ref"] is None
    assert saved["cooldown_until"]

    # тик 3 — в пределах паузы: молчим, хотя окно всё ещё пробито
    assert bpw.main() == 0
    assert capsys.readouterr().out == ""


def test_main_is_silent_when_source_is_down(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(bpw, "STATE", str(tmp_path / "state.json"))
    monkeypatch.setattr(bpw, "fetch_price", lambda: {"ok": False})
    assert bpw.main() == 0
    assert capsys.readouterr().out == ""
    assert not (tmp_path / "state.json").exists()


def test_first_tick_seeds_hourly_history_and_stays_silent(monkeypatch, tmp_path, capsys):
    """Первый тик после включения: подтягиваем часовую историю и молчим, даже если
    формально пробит суточный порог — событие разберём на следующем тике."""
    monkeypatch.setattr(bpw, "STATE", str(tmp_path / "state.json"))
    real_now = datetime.now(timezone.utc)
    monkeypatch.setattr(bpw, "seed_hourly_samples", lambda: [
        {"ts": (real_now - timedelta(hours=24)).isoformat(), "price": 0.000500},
        {"ts": (real_now - timedelta(hours=1)).isoformat(), "price": 0.000700},
    ])
    monkeypatch.setattr(bpw, "fetch_price", lambda: {
        "ok": True, "price": 0.000900, "mc": 1, "vol": 2, "chg": 0.0, "buy_ratio": None,
    })
    assert bpw.main() == 0
    assert capsys.readouterr().out == ""
    saved = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert len(saved["samples"]) == 3        # две засеянные свечи + текущий тик
    assert saved["anomaly_ref"] is None


class _FakeResp:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_seed_hourly_samples_parses_and_drops_unfinished_candle(monkeypatch):
    base = 1_760_000_000
    payload = {"data": {"attributes": {"ohlcv_list": [
        [base + 7200, 0, 0, 0, 0.000800, 100],   # новейшая — ещё формируется
        [base + 3600, 0, 0, 0, 0.000700, 100],
        [base, 0, 0, 0, 0.000600, 100],
    ]}}}
    monkeypatch.setattr(bpw.urllib.request, "urlopen",
                        lambda req, timeout=20: _FakeResp(payload))
    out = bpw.seed_hourly_samples()
    assert [s["price"] for s in out] == [0.000600, 0.000700]
    assert out[0]["ts"] < out[1]["ts"]
