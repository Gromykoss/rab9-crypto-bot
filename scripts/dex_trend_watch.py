#!/usr/bin/env python3
"""Вотч DEX-трендов и новых пулов Solana (02.12.2026, решение владельца — «расширить охват»).

Зачем: остальные контуры следят только за уже известными токенами (CLAUDIA,
BURNIE, GROKSIE, MSF-поток). Токен попадает в поле зрения после разгона — когда
возвращаться поздно. Здесь витрины GeckoTerminal (тренды и новые пулы Solana):
токен виден ДО того, как он попадёт в наш список.

Что делает за тик (крон, no_agent, тишина в норме):
  • берёт топ-20 трендовых пулов Solana (trending_pools) и свежие пулы (new_pools);
  • жёсткий фильтр по деньгам (см. константы) — нанокапы и «витрины» не проходят;
  • сообщает только НОВЫЕ записи (дедуп 24 ч), не более MAX_ITEMS в сообщении и
    не чаще раза в час — иначе это спам, а не сигнал.

Данные: data/dex_trend_state.json. Доставка: печать в stdout → крон
(no_agent, deliver=telegram).

Запуск: python3 scripts/dex_trend_watch.py
"""

from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAB9_DIR = Path("/home/hermes-workspace/rab9")
STATE_PATH = RAB9_DIR / "data" / "dex_trend_state.json"
BISHKEK = timezone(timedelta(hours=5))
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) RAB9/1.0"}

TRENDING_URL = "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page=1"
NEW_POOLS_URL = "https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page=1"

# ── пороги отбора (антиспам) ─────────────────────────────────────────────────
TREND_MIN_LIQ = 150_000.0        # тренды: ликвидность
TREND_MIN_VOL24 = 1_000_000.0    # тренды: объём за сутки
TREND_MIN_TXNS24 = 1_500         # тренды: сделок за сутки
TREND_MIN_AGE_H = 2.0            # тренды: возраст пула (моложе — ещё не тренд)
NEW_MIN_LIQ = 60_000.0           # новые пулы: ликвидность
NEW_MIN_VOL24 = 300_000.0        # новые пулы: объём за сутки
NEW_MAX_AGE_H = 24.0             # новые пулы: возраст

SEEN_TTL_H = 24                  # сколько помним сообщённое (дедуп)
MAX_ITEMS = 5                    # сколько токенов кладём в одно сообщение
TREND_SLOTS = 3                  # резерв слотов под тренды
NEW_SLOTS = 2                    # резерв слотов под новые пулы (свежие находки)
DIGEST_COOLDOWN_MIN = 60         # не чаще одного сообщения в час
SEEN_KEEP = 2000


def now_bk() -> datetime:
    return datetime.now(timezone.utc).astimezone(BISHKEK)


def _get_json(url: str, timeout: int = 25) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def pool_row(entry: dict, now: datetime) -> dict | None:
    """Нормализует запись GeckoTerminal в плоский словарь (или None)."""
    attrs = (entry or {}).get("attributes") or {}
    address = attrs.get("address") or entry.get("id") or ""
    if not address:
        return None
    created = parse_ts(attrs.get("pool_created_at"))
    age_h = (now - created).total_seconds() / 3600.0 if created else None
    txns = (attrs.get("transactions") or {}).get("h24") or {}
    chg = (attrs.get("price_change_percentage") or {}).get("h24")
    name = str(attrs.get("name") or "")
    symbol = name.split("/")[0].strip() or name or "?"
    return {
        "pool": address,
        "symbol": symbol,
        "age_h": age_h,
        "liq": _f(attrs.get("reserve_in_usd")),
        "mc": _f(attrs.get("market_cap_usd") or attrs.get("fdv_usd")),
        "vol24": _f((attrs.get("volume_usd") or {}).get("h24")),
        "txns24": int(_f(txns.get("buys")) + _f(txns.get("sells"))),
        "chg24": _f(chg) if chg is not None else None,
    }


def accept_trending(row: dict) -> bool:
    if row["liq"] < TREND_MIN_LIQ or row["vol24"] < TREND_MIN_VOL24:
        return False
    if row["txns24"] < TREND_MIN_TXNS24:
        return False
    return row["age_h"] is None or row["age_h"] >= TREND_MIN_AGE_H


def accept_new(row: dict) -> bool:
    if row["liq"] < NEW_MIN_LIQ or row["vol24"] < NEW_MIN_VOL24:
        return False
    return row["age_h"] is None or row["age_h"] <= NEW_MAX_AGE_H


def prune_seen(seen: dict, now: datetime) -> dict:
    keep = {}
    for pool, ts in (seen or {}).items():
        parsed = parse_ts(ts)
        if parsed and (now - parsed) < timedelta(hours=SEEN_TTL_H):
            keep[pool] = ts
    return keep


def collect(rows: list, accept, seen: dict, source: str) -> list:
    out = []
    for entry in rows:
        row = pool_row(entry, now=datetime.now(timezone.utc))
        if not row or row["pool"] in seen:
            continue
        if not accept(row):
            continue
        row["source"] = source
        out.append(row)
    return out


def fu(v) -> str:
    v = _f(v)
    if v >= 1_000_000:
        return "$%.2f млн" % (v / 1_000_000)
    if v >= 1_000:
        return "$%.1f тыс." % (v / 1_000)
    return "$%.0f" % v


def format_digest(items: list) -> str:
    lines = ["🛰 НОВОЕ В DEX-ВИТРИНАХ (Solana): %d" % len(items)]
    for i, row in enumerate(items, 1):
        age = "%d ч" % row["age_h"] if row.get("age_h") is not None else "?"
        chg = row.get("chg24")
        chg_s = "%+.0f%% за 24ч" % chg if chg is not None else "Δ24ч н/д"
        mc = ("капа %s · " % fu(row["mc"])) if row.get("mc") else ""
        lines.append(
            "%d) %s · %sликв %s · объём 24ч %s · сделок %s · %s · возраст %s · %s\n   https://dexscreener.com/solana/%s"
            % (i, row["symbol"], mc, fu(row["liq"]), fu(row["vol24"]),
               "{:,}".format(row["txns24"]).replace(",", " "), chg_s, age,
               row["source"], row["pool"])
        )
    lines.append("🔎 Что это значит: токен уже на витрине трендов (или только что "
                 "создан с реальными деньгами). Это повод проверить его вручную, "
                 "не рекомендация входа.")
    return "\n".join(lines)


def pick_digest(rows: list, trend_slots: int = TREND_SLOTS,
                new_slots: int = NEW_SLOTS) -> list:
    """Что кладём в одно сообщение: резервируем слоты под новые пулы, чтобы свежие
    находки не вытеснялись вечными трендами (TRUMP/ZEC сидят в топе месяцами)."""
    trends = [r for r in rows if r["source"] == "тренды"]
    news = [r for r in rows if r["source"] != "тренды"]
    picked = trends[:trend_slots] + news[:new_slots]
    rest = trends[trend_slots:] + news[new_slots:]
    picked += [r for r in rest if r not in picked][:max(0, MAX_ITEMS - len(picked))]
    return picked[:MAX_ITEMS]


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"seen": {}, "last_digest": None}


def save_state(state: dict) -> bool:
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(STATE_PATH)
        return True
    except OSError as exc:
        print("журнал не сохранён: %s" % exc, file=sys.stderr)
        return False


def cooldown_ok(state: dict, now: datetime) -> bool:
    last = parse_ts(state.get("last_digest"))
    if last is None:
        return True
    return (now - last) >= timedelta(minutes=DIGEST_COOLDOWN_MIN)


def main() -> int:
    state = load_state()
    now = datetime.now(timezone.utc)
    seen = prune_seen(state.get("seen") or {}, now)

    found: list = []
    for url, accept, source in ((TRENDING_URL, accept_trending, "тренды"),
                                (NEW_POOLS_URL, accept_new, "новый пул")):
        try:
            entries = (_get_json(url).get("data") or [])
        except Exception as exc:  # noqa: BLE001 — витрина недоступна: тишина
            print("витрина %s недоступна: %s" % (source, exc), file=sys.stderr)
            continue
        found.extend(collect(entries, accept, seen, source))

    # дедуп внутри тика + сортировка: сначала тренды по объёму, затем новые пулы
    uniq: dict = {}
    for row in found:
        uniq.setdefault(row["pool"], row)
    rows = sorted(uniq.values(),
                  key=lambda r: (r["source"] != "тренды", -r["vol24"]))

    out: list = []
    if rows and cooldown_ok(state, now):
        picked = pick_digest(rows)
        for row in picked:
            seen[row["pool"]] = now.isoformat()
        state["last_digest"] = now.isoformat()
        out.append(format_digest(picked))
    elif rows:
        print("новых записей %d, но кулдаун %d мин — молчу" % (len(rows), DIGEST_COOLDOWN_MIN),
              file=sys.stderr)
        for row in rows[:MAX_ITEMS]:
            seen[row["pool"]] = now.isoformat()   # не копим к следующему тику

    state["seen"] = dict(sorted(seen.items(), key=lambda kv: kv[1])[-SEEN_KEEP:])
    if not save_state(state):
        print("сообщение подавлено: журнал не сохранён", file=sys.stderr)
        return 1
    for msg in out:
        print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
