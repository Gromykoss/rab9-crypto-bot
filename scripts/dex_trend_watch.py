#!/usr/bin/env python3
"""Вотч DEX-трендов и новых пулов Solana (02.12.2026, решение владельца — «расширить охват»).

Зачем: остальные контуры следят только за уже известными токенами (CLAUDIA,
BURNIE, MSF-поток). Токен попадает в поле зрения после разгона — когда
возвращаться поздно. Здесь витрины GeckoTerminal (тренды и новые пулы Solana):
токен виден ДО того, как он попадёт в наш список.

Что делает за тик (крон, no_agent, тишина в норме):
  • берёт топ-20 трендовых пулов Solana (trending_pools) и свежие пулы (new_pools);
  • жёсткий фильтр по деньгам (см. константы) — нанокапы и «витрины» не проходят;
    **и потолок капитализации $3 млн** — крупнее не интересно: лёгкие деньги там уже
    сделаны (указание владельца 03.12.2026: «не выше 3 млн»);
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
TREND_MIN_LIQ = 60_000.0         # тренды: ликвидность. Было $150 тыс., но с потолком
                                 # капы $3 млн такие токены не проходили: в выдаче
                                 # 03.12 у всех малых кап ликвидность $6–95 тыс.
TREND_MIN_VOL24 = 300_000.0      # тренды: объём за сутки (было $1 млн, та же причина)
TREND_MIN_TXNS24 = 1_500         # тренды: сделок за сутки
TREND_MIN_TRADERS = 300          # тренды: живых трейдеров (если API отдаёт поле)
TREND_MIN_AGE_H = 2.0            # тренды: возраст пула (моложе — ещё не тренд)
# Владелец 03.12.2026 после сводки с SI ($18 млн) и Bonk ($186 млн): «нужно снизить
# капитализацию не выше 3 млн». Кап выше — уже не ранняя находка, а состоявшийся
# токен: движение в нём даёт проценты, а не иксы, и новости по нему мы не ловим.
MC_MAX_USD = 3_000_000.0         # потолок капитализации для обеих витрин
NEW_MIN_LIQ = 60_000.0           # новые пулы: ликвидность
NEW_MIN_VOL24 = 300_000.0        # новые пулы: объём за сутки
NEW_MAX_AGE_H = 24.0             # новые пулы: возраст

# ── антискам для новых пулов (03.12.2026) ────────────────────────────────────
# Повод: EXEN (пул создан 03.12 00:25 UTC) попал в сводку как «новый пул с
# реальными деньгами»: 6 минут от роду, 18 сделок, +587 657% за полчаса,
# «ликвидность $927 тыс.». Классическая разводка: цена раздута парой покупок,
# «ликвидность» на 50% — бумажная стоимость раздутого токена, а не деньги.
# Такие записи не должны проходить: смотрим не на витрину, а на реальную торговлю.
NEW_MIN_AGE_MIN = 30.0           # моложе получаса — ещё не пул, а секунды после создания
NEW_MIN_TXNS = 60                # сделок за сутки: меньше — это один-два кошелька
NEW_MIN_TRADERS = 30             # уникальных трейдеров за сутки (нет поля — не проверяем)
NEW_MAX_CHG24 = 1_000.0          # разгон больше ×11 за сутки — вход уже поздний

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
    chg1h = (attrs.get("price_change_percentage") or {}).get("h1")
    traders = txns.get("unique_traders")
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
        "traders24": int(_f(traders)) if traders is not None else None,
        "chg24": _f(chg) if chg is not None else None,
        "chg1h": _f(chg1h) if chg1h is not None else None,
    }


def _cap_ok(row: dict) -> bool:
    """Потолок капитализации $3 млн. Неизвестная капа — не пропускаем.

    «Не выше 3 млн» — условие находки: без капы проверить его нельзя, поэтому
    запись без market_cap/fdv в витрину не идёт.
    """
    mc = row.get("mc") or 0.0
    return 0.0 < mc <= MC_MAX_USD


def accept_trending(row: dict) -> bool:
    if not _cap_ok(row):
        return False
    if row["liq"] < TREND_MIN_LIQ or row["vol24"] < TREND_MIN_VOL24:
        return False
    if row["txns24"] < TREND_MIN_TXNS24:
        return False
    traders = row.get("traders24")
    if traders is not None and traders < TREND_MIN_TRADERS:
        return False
    return row["age_h"] is None or row["age_h"] >= TREND_MIN_AGE_H


def accept_new(row: dict) -> bool:
    if not _cap_ok(row):
        return False
    if row["liq"] < NEW_MIN_LIQ or row["vol24"] < NEW_MIN_VOL24:
        return False
    if row["age_h"] is not None:
        if row["age_h"] > NEW_MAX_AGE_H:
            return False
        if row["age_h"] * 60.0 < NEW_MIN_AGE_MIN:
            return False
    if row["txns24"] < NEW_MIN_TXNS:
        return False
    traders = row.get("traders24")
    if traders is not None and traders < NEW_MIN_TRADERS:
        return False
    chg = row.get("chg24")
    if chg is not None and abs(chg) > NEW_MAX_CHG24:
        return False
    return True


def prune_seen(seen: dict, now: datetime) -> dict:
    keep = {}
    for pool, ts in (seen or {}).items():
        parsed = parse_ts(ts)
        if parsed and (now - parsed) < timedelta(hours=SEEN_TTL_H):
            keep[pool] = ts
    return keep


DEX_PAIR_URL = "https://api.dexscreener.com/latest/dex/pairs/solana/%s"
MC_TTL_H = 2.0                   # кэш капы для новых пулов
MC_CACHE_KEEP = 300              # записей кэша в журнале
PENDING_TTL_H = 2.0              # сколько держим находку, не показанную из-за кулдауна
PENDING_MAX = 10                 # сколько отложенных записей храним
DIGEST_COOLDOWN_GRACE_S = 60     # допуск к кулдауну: крон не стартует секунда-в-секунду


def resolve_mc(pool: str, state: dict) -> float:
    """Капа нового пула: GeckoTerminal её не отдаёт (null), берём DexScreener.

    Без капы нельзя выполнить условие владельца «не выше 3 млн», поэтому новый пул
    без разрешённой капы в сводку не идёт. Кэш 2 ч — витрина новых пулов меняется
    каждые 15 минут, повторно дёргать биржу по тому же адресу незачем.
    """
    cache = state.setdefault("mc_cache", {})
    entry = cache.get(pool)
    if isinstance(entry, dict):
        ts = parse_ts(entry.get("ts"))
        if ts and (datetime.now(timezone.utc) - ts) < timedelta(hours=MC_TTL_H):
            return _f(entry.get("mc"))
    mc = 0.0
    try:
        pairs = (_get_json(DEX_PAIR_URL % pool, timeout=15).get("pairs") or [])
        if pairs:
            mc = _f(pairs[0].get("marketCap") or pairs[0].get("fdv"))
    except Exception:  # noqa: BLE001 — капы нет: запись не показываем
        mc = 0.0
    cache[pool] = {"mc": mc, "ts": datetime.now(timezone.utc).isoformat()}
    return mc


def collect(rows: list, accept, seen: dict, source: str, state: dict | None = None) -> list:
    out = []
    for entry in rows:
        row = pool_row(entry, now=datetime.now(timezone.utc))
        if not row or row["pool"] in seen:
            continue
        if row["mc"] <= 0 and state is not None:
            row["mc"] = resolve_mc(row["pool"], state)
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


def fmt_age(hours) -> str:
    if hours is None:
        return "?"
    if hours < 1.0:
        return "%d мин" % max(1, int(round(hours * 60)))
    return "%d ч" % int(hours)


def format_digest(items: list) -> str:
    lines = ["🛰 НОВОЕ В DEX-ВИТРИНАХ (Solana): %d" % len(items)]
    for i, row in enumerate(items, 1):
        chg = row.get("chg24")
        chg_s = "%+.0f%% за 24ч" % chg if chg is not None else "Δ24ч н/д"
        mc = ("капа %s · " % fu(row["mc"])) if row.get("mc") else ""
        traders = row.get("traders24")
        traders_s = (" · трейдеров %s" % "{:,}".format(traders).replace(",", " ")) if traders else ""
        lines.append(
            "%d) %s · %sликв %s · объём 24ч %s · сделок %s%s · %s · возраст %s · %s\n   https://dexscreener.com/solana/%s"
            % (i, row["symbol"], mc, fu(row["liq"]), fu(row["vol24"]),
               "{:,}".format(row["txns24"]).replace(",", " "), traders_s, chg_s,
               fmt_age(row.get("age_h")), row["source"], row["pool"])
        )
    lines.append("🔎 Что это значит: пул попал на витрину трендов или создан недавно при "
                 "заметных деньгах. Это повод проверить вручную (ликвидность, держатели, "
                 "кто и сколько сделок делает) — не рекомендация входа. Один скачок цены "
                 "без сделок и трейдеров — это не сигнал, а разводка.")
    return "\n".join(lines)


def rank_rows(rows) -> list:
    """Порядок для выбора в сводку.

    Тренды — по суточному движению, а не по абсолютному объёму: иначе вечные
    гиганты (TRUMP, ZEC) занимают все 3 слота, и разгон вроде JOB 02.12
    (+84% за день при объёме $1,66 млн) в сводку не попадает.
    Новые пулы — по объёму.
    """
    def key(row):
        if row.get("source") == "тренды":
            return (0, -(_f(row.get("chg24"))), -_f(row.get("vol24")))
        return (1, -_f(row.get("vol24")))
    return sorted(rows, key=key)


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
    # Допуск 60 с: крон стартует на секунды раньше/позже, и без него тик, до которого
    # ровно час «не дотянул» на 0,01 с, переносит сводку на следующие 15 минут
    # (03.12: 04:30:22.774 против 03:30:22.780 — разница 59 мин 59,99 с).
    grace = timedelta(seconds=DIGEST_COOLDOWN_GRACE_S)
    return (now - last) >= timedelta(minutes=DIGEST_COOLDOWN_MIN) - grace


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
        found.extend(collect(entries, accept, seen, source, state))

    # дедуп внутри тика + сортировка: сначала тренды по объёму, затем новые пулы
    uniq: dict = {}
    for row in found:
        uniq.setdefault(row["pool"], row)
    rows = rank_rows(list(uniq.values()))

    # Отложенные с прошлого тика (кулдаун не должен съедать находку): подмешиваем
    # их к текущим и показываем один раз, когда пауза кончилась.
    pending = []
    for item in (state.get("pending") or []):
        ts = parse_ts(item.get("ts"))
        row = item.get("row") or {}
        if not ts or (now - ts) > timedelta(hours=PENDING_TTL_H):
            continue
        if row.get("pool") and row["pool"] not in seen:
            pending.append(row)
    if pending:
        have = {r["pool"] for r in rows}
        rows = rank_rows(pending + [r for r in rows if r["pool"] not in have])

    out: list = []
    if rows and cooldown_ok(state, now):
        picked = pick_digest(rows)
        for row in picked:
            seen[row["pool"]] = now.isoformat()
        state["last_digest"] = now.isoformat()
        state["pending"] = []
        out.append(format_digest(picked))
    elif rows:
        # Кулдаун — пауза, а не отказ: держим записи до следующего тика, иначе
        # находка, попавшая в «тихую» минуту, теряется навсегда (03.12 04:00:
        # Jellykit и Warren нашлись, но были списаны и в чат не ушли).
        state["pending"] = [{"ts": now.isoformat(), "row": r} for r in rows[:PENDING_MAX]]
        print("новых записей %d, но кулдаун %d мин — молчу" % (len(rows), DIGEST_COOLDOWN_MIN),
              file=sys.stderr)

    state["seen"] = dict(sorted(seen.items(), key=lambda kv: kv[1])[-SEEN_KEEP:])
    mc_cache = state.get("mc_cache") or {}
    state["mc_cache"] = dict(sorted(mc_cache.items(),
                                    key=lambda kv: (kv[1] or {}).get("ts") or "")[-MC_CACHE_KEEP:])
    if not save_state(state):
        print("сообщение подавлено: журнал не сохранён", file=sys.stderr)
        return 1
    for msg in out:
        print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
