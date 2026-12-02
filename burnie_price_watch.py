#!/usr/bin/env python3
"""BURNIE price watch — аномалии цены (DexScreener, бесплатно, без X-кредитов).

Паттерн: no_agent cron каждые 15 мин. В норме — тишина (пустой stdout).

Что изменено 02.12.2026 по прямому указанию владельца (было: тик 4 ч и сравнение
с ценой прошлого запуска → 50 запусков, 0 алертов; ход 22.11 +24,8% не тронул
порог ни на одном тике, потому что baseline сдвигался вместе с ценой):
- тик 4 ч → 15 мин (расписание крона);
- сравнение не с прошлым запуском, а со скользящим окном: цена час назад и цена
  сутки назад (история сэмплов в журнале). Порог ±20% — решение Сергея 21.08.2026,
  не меняется;
- доставка: печать в stdout → крон (deliver=telegram). Прямой Bot API с токеном
  из rab9/.env отдаёт 401 (там токен бота ядра) — алерт молча терялся бы.

Двухфазная логика (сохранена):
- пробитие порога в любом окне → короткий алерт по цене;
- на следующем тике (~15 мин) аномалия удержалась (не откатилась за порог) →
  полный отчёт (запускает burnie_sentiment_tracker.py, тратит X-кредиты);
  откатилась — тишина;
- после разобранного события — пауза (60 мин после ложной тревоги, 120 мин после
  подтверждения), чтобы одно движение не рассылалось по кругу.

Время в алертах — московское (UTC+3, фиксированно, без перехода на летнее).
"""

import json
import os
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone

RAB9_DIR = "/home/hermes-workspace/rab9"
SCRIPTS_DIR = "/home/hermes-workspace/.hermes/profiles/rab9/scripts"
STATE = os.path.join(SCRIPTS_DIR, "burnie_price_state.json")

BURNIE_MINT = "CGEDT9QZDvvH5GmVkWJH2BXiMJqMJySC9ihWyr7Spump"
BURNIE_POOL = "5tYFviFWQRKV9BJSTHGitbdqEYC1BGUgRUDnSADUXqJP"   # глубочайший пул (pumpswap)
THRESHOLD_PCT = 20.0             # порог аномалии (решение Сергея 21.08.2026)
MSK_OFFSET = timedelta(hours=3)  # Москва UTC+3, фиксированно
WINDOWS = ((1, "за час"), (24, "за сутки"))   # скользящие окна сравнения
SAMPLE_KEEP = 200                # ~50 ч истории при тике раз в 15 мин
COOLDOWN_FALSE_MIN = 60          # пауза после ложной тревоги
COOLDOWN_CONFIRM_MIN = 120       # пауза после подтверждённого события

DEX_HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) RAB9/1.0"}
GT_OHLCV_HOUR = ("https://api.geckoterminal.com/api/v2/networks/solana/pools/"
                 "%s/ohlcv/hour?limit=25&aggregate=1")



def parse_ts(value):
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def msk_now():
    return datetime.now(timezone.utc) + MSK_OFFSET


def fetch_price():
    """Текущая цена BURNIE через DexScreener (бесплатно). {ok, price, mc, vol, chg, buy_ratio}."""
    out = {"ok": False}
    try:
        url = "https://api.dexscreener.com/latest/dex/tokens/%s" % BURNIE_MINT
        req = urllib.request.Request(url, headers=DEX_HEADERS)
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        pairs = data.get("pairs") or []
        best = None
        for p in pairs:
            if not isinstance(p, dict):
                continue
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
            if best is None or liq > float((best.get("liquidity") or {}).get("usd") or 0):
                best = p
        if not best:
            return out
        price = best.get("priceUsd")
        # buy/sell ratio 24h (manipulation research §3/§4): buy_ratio ≥1.3 → подтверждение
        # покупками; <0.5 → dump. Из DexScreener txns.h24, бесплатно.
        buy_ratio = None
        try:
            txns_h24 = (best.get("txns") or {}).get("h24") or {}
            buy_24h = txns_h24.get("buys")
            sell_24h = txns_h24.get("sells")
            if buy_24h is not None and sell_24h is not None:
                b, s = int(buy_24h), int(sell_24h)
                buy_ratio = round(b / s, 2) if s > 0 else None
        except (TypeError, ValueError):
            buy_ratio = None
        out.update({
            "ok": True,
            "price": float(price) if price else None,
            "mc": best.get("marketCap"),
            "vol": (best.get("volume") or {}).get("h24"),
            "chg": (best.get("priceChange") or {}).get("h24"),
            "buy_ratio": buy_ratio,
        })
    except Exception:
        pass
    return out


def load_state():
    if os.path.exists(STATE):
        try:
            with open(STATE) as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"samples": [], "anomaly_ref": None, "cooldown_until": None,
            "baseline_price": None, "baseline_ts": None}


def save_state(st):
    try:
        tmp = STATE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(tmp, STATE)   # CP-5: атомарная замена
    except OSError:
        pass


def _fmt_usd(v):
    try:
        return "${:,.2f}".format(float(v))
    except (TypeError, ValueError):
        return "N/A"


def _fmt_price(v):
    try:
        return "${:.6f}".format(float(v))
    except (TypeError, ValueError):
        return "N/A"


def _fmt_buy_ratio(v):
    """Buy/Sell 24h с расшифровкой (manipulation research §4: ≥1.3 подтверждение, <0.5 dump)."""
    if v is None:
        return "нет данных"
    try:
        r = float(v)
    except (TypeError, ValueError):
        return "нет данных"
    if r >= 1.3:
        tag = "покупки доминируют"
    elif r < 0.5:
        tag = "продажи доминируют ⚠️"
    else:
        tag = "смешанно"
    return "%.2f (%s)" % (r, tag)


def run_full_tracker():
    """Запуск полного BURNIE-трекера; возвращает stdout (готовый отчёт)."""
    try:
        proc = subprocess.run(
            ["python3", "burnie_sentiment_tracker.py"],
            cwd=RAB9_DIR, capture_output=True, text=True, timeout=240,
        )
        out = (proc.stdout or "").strip()
        return out if out and out != "[SILENT]" else ""
    except Exception:
        return ""


def seed_hourly_samples():
    """Первичная история: закрытые часовые свечи GeckoTerminal (чтобы окна 1ч/24ч
    работали с первого дня, а не через сутки после включения).

    Последняя свеча в ответе витрины ещё формируется — её отбрасываем. Сбой
    витрины = пусто: контур просто начнёт копить историю сам.
    """
    try:
        req = urllib.request.Request(GT_OHLCV_HOUR % BURNIE_POOL, headers=DEX_HEADERS)
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        raw = ((payload.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    except Exception:
        return []
    out = []
    for c in raw:
        try:
            out.append({"ts": datetime.fromtimestamp(int(c[0]), timezone.utc).isoformat(),
                        "price": float(c[4])})
        except (IndexError, TypeError, ValueError):
            continue
    out.sort(key=lambda s: s["ts"])
    return out[:-1][-SAMPLE_KEEP:] if len(out) > 1 else []   # без текущей незакрытой свечи


# ── логика решения (чистые функции — проверяются юнит-тестами) ────────────────
def ref_price(samples, now, hours):
    """Цена из самого свежего сэмпла не новее (now - hours). None, если истории нет."""
    target = now - timedelta(hours=hours)
    best = None
    for s in samples or []:
        ts = parse_ts((s or {}).get("ts"))
        if ts is None or ts > target:
            continue
        if (s or {}).get("price") is None:
            continue
        best = s
    return float(best["price"]) if best else None


def anomaly_windows(samples, curr, now):
    """Какие скользящие окна пробили порог: [{hours, label, ref, delta}, ...]."""
    hits = []
    for hours, label in WINDOWS:
        ref = ref_price(samples, now, hours)
        if not ref:
            continue
        delta = (curr - ref) / ref * 100.0
        if abs(delta) >= THRESHOLD_PCT:
            hits.append({"hours": hours, "label": label, "ref": ref, "delta": delta})
    return hits


def decide(st, curr, now):
    """Чистое решение по тику: (kind, info), kind ∈ silent|alert|confirmed|false_alarm."""
    cooldown = parse_ts(st.get("cooldown_until"))
    if cooldown and cooldown > now:
        return "silent", None
    anomaly_ref = st.get("anomaly_ref")
    if anomaly_ref:
        ref = float(anomaly_ref.get("price") or 0)
        delta = (curr - ref) / ref * 100.0 if ref else 0.0
        if abs(delta) >= THRESHOLD_PCT:
            return "confirmed", {"ref": ref, "delta": delta,
                                 "label": anomaly_ref.get("label") or "за час"}
        return "false_alarm", {"ref": ref, "delta": delta}
    hits = anomaly_windows(st.get("samples") or [], curr, now)
    if hits:
        return "alert", max(hits, key=lambda h: abs(h["delta"]))
    return "silent", None


def _alert_text(dex, info, now):
    return (
        "🚨 BURNIE — аномалия цены\n"
        "💵 Цена: %s (было %s %s назад, %+.1f%%)\n"
        "💰 Капитализация: %s | Объём 24ч: %s | За 24ч: %+.1f%%\n"
        "📊 Buy/Sell 24ч: %s\n"
        "⏱ %s МСК\n"
        "🔍 Проверю удержание на следующем тике (~15 мин) — если подтвердится, пришлю полный отчёт."
    ) % (
        _fmt_price(dex.get("price")),
        _fmt_price(info.get("ref")),
        info.get("label") or "",
        info.get("delta") or 0.0,
        _fmt_usd(dex.get("mc")),
        _fmt_usd(dex.get("vol")),
        float(dex.get("chg") or 0),
        _fmt_buy_ratio(dex.get("buy_ratio")),
        now.strftime("%d.%m %H:%M"),
    )


def _confirmed_text(full):
    if full:
        return "✅ BURNIE — аномалия цены подтверждена. Полный отчёт:\n\n" + full
    return "✅ BURNIE — аномалия цены подтверждена, но полный трекер не отработал."


def main():
    st = load_state()
    dex = fetch_price()
    if not dex.get("ok") or dex.get("price") is None:
        return 0  # сбой DexScreener — не спамим, тишина

    curr = float(dex["price"])
    now = datetime.now(timezone.utc)

    # Первый тик после включения: подтягиваем часовую историю (окна 1ч/24ч
    # заработают сразу) и молчим — событие выяснится уже на следующем тике.
    seeding = not st.get("samples")
    if seeding:
        st["samples"] = seed_hourly_samples()
    kind, info = ("silent", None) if seeding else decide(st, curr, now)
    msgs = []

    if kind == "alert" and info:
        st["anomaly_ref"] = {"price": curr, "ts": now.isoformat(),
                             "label": info["label"]}
        msgs.append(_alert_text(dex, info, now))
    elif kind == "confirmed":
        msgs.append(_confirmed_text(run_full_tracker()))
        st["anomaly_ref"] = None
        st["cooldown_until"] = (now + timedelta(minutes=COOLDOWN_CONFIRM_MIN)).isoformat()
    elif kind == "false_alarm":
        st["anomaly_ref"] = None
        st["cooldown_until"] = (now + timedelta(minutes=COOLDOWN_FALSE_MIN)).isoformat()

    samples = list(st.get("samples") or [])
    samples.append({"ts": now.isoformat(), "price": curr})
    st["samples"] = samples[-SAMPLE_KEEP:]
    st["baseline_price"] = curr
    st["baseline_ts"] = now.isoformat()
    st["last_check"] = now.isoformat()
    save_state(st)

    for msg in msgs:
        print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
