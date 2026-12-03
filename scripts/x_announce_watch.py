#!/usr/bin/env python3
"""X-вотч анонсов по аккаунтам наблюдаемых токенов (02.12.2026, решение владельца).

Зачем: 01.12 CLAUDIA сделала +178% за час после анонса «голос Клодии добавлен в
Grok», а тизер «Some VERY BIG news coming soon» вышел в аккаунте проекта за
1 ч 15 мин ДО рывка цены. Цена — самый поздний индикатор; сам анонс виден раньше.

Что делает за тик (крон, no_agent, тишина в норме):
  • по каждому наблюдаемому X-аккаунту берёт последние посты веб-читалкой x_web
    (cookies профиля rab9, без кредитов X API);
  • сравнивает с журналом виденных id — сообщает только НОВЫЕ посты;
  • фильтр: текст совпал с ключевыми словами анонса (announcement, listing,
    partnership, airdrop, «big news», Grok voice, листинг на бирже) — ИЛИ это
    ретвит такого анонса (ретвиты приходят текстом «RT @author: …»);
  • для KOL-аккаунтов (запись с pattern) правило другое: ловим ЛЮБОЙ пост, где
    есть тикер (для JOB — «$JOB»/«dogwifjob»), без требования слов-анонсов.
    Основание 03.12: запал JOB 01.12 19:50 шёл через 2 минуты после твита
    @BrotherMKT, а вспышка 02.12 20:05–20:25 — внутри поста @CookerFlips;
  • свежесть: сообщаем только посты не старше RECENT_HOURS (иначе после простоя
    прилетел бы весь бэклог);
  • антиспам: не больше MAX_PER_RUN сообщений за тик и не чаще COOLDOWN_MIN
    минут на аккаунт; первый запуск по аккаунту — только знакомство (молчит).

Данные: data/x_announce_state.json. Доставка: печать в stdout → крон
(no_agent, deliver=telegram). Секреты не логируются — cookies читает сам x_web.

Запуск: python3 scripts/x_announce_watch.py
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAB9_DIR = Path("/home/hermes-workspace/rab9")
STATE_PATH = RAB9_DIR / "data" / "x_announce_state.json"
BISHKEK = timezone(timedelta(hours=5))

# ── что наблюдаем ────────────────────────────────────────────────────────────
ACCOUNTS = [
    {"handle": "SolClaudia_", "symbol": "CLAUDIA", "role": "аккаунт проекта"},
    {"handle": "claudia_popstar", "symbol": "CLAUDIA", "role": "персонаж"},
    {"handle": "BurnieSendersX", "symbol": "BURNIE", "role": "аккаунт проекта"},
    {"handle": "dogwifjob_sol", "symbol": "JOB", "role": "аккаунт проекта"},
    # KOL-коллы (03.12.2026). Оба разгона JOB начались в пределах 0–20 минут от
    # их твитов: 01.12 19:48 @BrotherMKT — запал в 19:50; 02.12 20:23
    # @CookerFlips — вспышка 20:05–20:25. Для них ловим ЛЮБОЙ пост про токен,
    # а не только слова-триггеры: упоминание у такого аккаунта само по себе событие.
    {"handle": "CookerFlips", "symbol": "JOB", "role": "KOL-колл", "match": "symbol",
     "pattern": r"\$job\b|dogwifjob"},
    {"handle": "BrotherMKT", "symbol": "JOB", "role": "KOL-колл", "match": "symbol",
     "pattern": r"\$job\b|dogwifjob"},
]

# ── пороги ───────────────────────────────────────────────────────────────────
# Ключевые слова анонса. «grok» держим узко: сам факт упоминания Grok — это и
# был драйвер 01.12 (голос в Grok Voice Library), но пустые упоминания не ловим.
KEYWORDS = (
    "announce", "announcement", "listing", "listed on", "list on",
    "partnership", "partnered", "airdrop", "integration", "integrated",
    "big news", "major news", "huge news", "tier-1", "tier 1",
    "binance", "coinbase", "okx", "bybit", "kraken", "upbit", "gate.io",
    "grok voice", "voice on", "voice library", "voice has", "is now a voice",
    "now live", "goes live", "launching", "we launched", "official launch",
    "анонс", "листинг", "партнёрств", "партнерств", "запуск",
)
KEYWORD_RE = re.compile("|".join(re.escape(k) for k in KEYWORDS), re.IGNORECASE)

RECENT_HOURS = 6          # старше — не сообщаем (бэклог после простоя)
COOLDOWN_MIN = 20         # антиспам на аккаунт
MAX_PER_RUN = 3           # не больше сообщений за тик
SEEN_KEEP = 400           # журнал виденных id на аккаунт
TEXT_LIMIT = 400          # сколько символов поста кладём в сообщение
FETCH_COUNT = 20          # сколько последних постов просим у x_web


# ── утилиты ──────────────────────────────────────────────────────────────────
def now_bk() -> datetime:
    return datetime.now(timezone.utc).astimezone(BISHKEK)


def _xweb():
    """Ленивая загрузка веб-читалки X (в тестах подменяется)."""
    os.environ.setdefault("X_BACKEND", "web")
    if str(RAB9_DIR) not in sys.path:      # крон может стартовать из другого cwd
        sys.path.insert(0, str(RAB9_DIR))
    import x_web  # noqa: PLC0415 — импорт внутри функции: тесты не ходят в сеть
    return x_web


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"accounts": {}}


def save_state(state: dict) -> bool:
    """Атомарная запись (CP-5: tmp → replace)."""
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(STATE_PATH)
        return True
    except OSError as exc:
        print("журнал не сохранён: %s" % exc, file=sys.stderr)
        return False


def parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def matches(text: str) -> list:
    """Какие ключевые слова анонса найдены в тексте поста."""
    return sorted({m.group(0).lower() for m in KEYWORD_RE.finditer(text or "")})


def symbol_matches(cfg: dict, text: str) -> list:
    """Упоминания тикера — режим KOL-аккаунтов (match=symbol).

    У KOL ловим сам факт поста про токен ($JOB в каштаге, dogwifjob, адрес),
    а не слова «announcement»: 02.12 у @CookerFlips это был обычный пост
    «ATH on $JOB. Called it yesterday», и он совпал с началом вспышки.
    """
    pattern = cfg.get("pattern")
    if not pattern:
        return []
    return sorted({m.group(0).lower() for m in re.compile(pattern, re.IGNORECASE).finditer(text or "")})


def fresh(post: dict, now: datetime, hours: int = RECENT_HOURS) -> bool:
    ts = parse_ts(post.get("created_at"))
    if ts is None:
        return False
    return (now - ts) <= timedelta(hours=hours)


def pick_new(posts: list, seen: set) -> list:
    """Новые посты (которых нет в журнале id), от свежих к старым."""
    out = [p for p in posts if isinstance(p, dict) and p.get("id") and p["id"] not in seen]
    return sorted(out, key=lambda p: str(p.get("created_at") or ""), reverse=True)


def cooldown_ok(acc_state: dict, now: datetime) -> bool:
    last = parse_ts(acc_state.get("last_alert"))
    if last is None:
        return True
    return (now - last) >= timedelta(minutes=COOLDOWN_MIN)


def format_msg(cfg: dict, post: dict) -> str:
    metrics = post.get("public_metrics") or {}
    text = " ".join(str(post.get("text") or "").split())
    if len(text) > TEXT_LIMIT:
        text = text[:TEXT_LIMIT] + "…"
    stamp = now_bk().strftime("%d.%m %H:%M")
    if cfg.get("match") == "symbol":
        return (
            "📣 KOL-ПОСТ ПО $%s: @%s\n"
            "🕒 %s Бишкек · ❤️ %s · 🔁 %s\n"
            "📝 %s\n"
            "📌 Посты этого аккаунта про JOB совпадали с началом разгона в пределах "
            "20 минут (01.12 и 02.12) — смотри цену и объём.\n"
            "🔗 https://x.com/%s/status/%s"
            % (cfg["symbol"], cfg["handle"], stamp,
               metrics.get("like_count", "?"), metrics.get("retweet_count", "?"),
               text, cfg["handle"], post["id"])
        )
    return (
        "📣 АНОНС В X: %s (%s)\n"
        "🕒 %s Бишкек · ❤️ %s · 🔁 %s\n"
        "📝 %s\n"
        "🔑 Совпало: %s\n"
        "🔗 https://x.com/%s/status/%s"
        % (cfg["symbol"], cfg.get("role") or "аккаунт", stamp,
           metrics.get("like_count", "?"), metrics.get("retweet_count", "?"),
           text, ", ".join(matches(text)), cfg["handle"], post["id"])
    )


def handle_account(cfg: dict, state: dict, now: datetime) -> list:
    """Новые анонсы одного аккаунта; первый запуск — только знакомство."""
    acc = state.setdefault("accounts", {}).setdefault(cfg["handle"], {})
    seen_list = acc.get("seen") or []
    seen = set(seen_list)
    x_web = _xweb()

    if not acc.get("user_id"):
        status, user, err = x_web.user_by_screen_name(cfg["handle"])
        uid = ((user or {}).get("data") or {}).get("id")
        if uid:
            acc["user_id"] = uid
        else:
            print("%s: аккаунт не разрешён (%s)" % (cfg["handle"], err or status), file=sys.stderr)
            return []

    status, payload, err = x_web.user_tweets(acc["user_id"], count=FETCH_COUNT)
    if not payload or not (payload.get("data") or []):
        if err:
            print("%s: X недоступен (%s)" % (cfg["handle"], err), file=sys.stderr)
        return []

    posts = [p for p in (payload.get("data") or []) if isinstance(p, dict) and "public_metrics" in p]
    if not acc.get("last_seen_at"):
        # первый запуск по аккаунту: запоминаем всё, что видим, и молчим
        acc["last_seen_at"] = now.isoformat()
        acc["seen"] = (seen_list + [p["id"] for p in posts])[-SEEN_KEEP:]
        return []

    new_posts = pick_new(posts, seen)
    acc["seen"] = (seen_list + [p["id"] for p in new_posts])[-SEEN_KEEP:]
    acc["last_seen_at"] = now.isoformat()

    msgs = []
    for post in new_posts:
        if not fresh(post, now):
            continue
        found = (symbol_matches(cfg, str(post.get("text") or ""))
                 if cfg.get("match") == "symbol"
                 else matches(str(post.get("text") or "")))
        if not found:
            continue
        if not cooldown_ok(acc, now):
            print("%s: анонс есть, но кулдаун %d мин — молчу" % (cfg["handle"], COOLDOWN_MIN),
                  file=sys.stderr)
            break
        msgs.append(format_msg(cfg, post))
        acc["last_alert"] = now.isoformat()
        break  # один анонс на аккаунт за тик
    return msgs


def main() -> int:
    state = load_state()
    now = datetime.now(timezone.utc)
    out: list = []
    for cfg in ACCOUNTS:
        try:
            out.extend(handle_account(cfg, state, now))
        except Exception as exc:  # noqa: BLE001 — один аккаунт не должен ломать остальные
            print("%s: %s" % (cfg.get("handle"), exc), file=sys.stderr)
    if len(out) > MAX_PER_RUN:
        print("анонсов %d — отправляю первые %d" % (len(out), MAX_PER_RUN), file=sys.stderr)
        out = out[:MAX_PER_RUN]
    if not save_state(state):
        print("сообщения подавлены: журнал не сохранён", file=sys.stderr)
        return 1
    for msg in out:
        print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
