"""Тесты контура X-вотча анонсов (02.12.2026).

Живые факты, на которых построены проверки (CLAUDIA, 01.12):
- тизер в аккаунте персонажа в 16:51 UTC — «Some VERY BIG news coming soon 👀✨» —
  вышел за 1 ч 15 мин до рывка цены (в 18:00);
- ретвит @anabology в 18:14:07 — «Claudia, the AI popstar, is now a voice on @Grok!».
Контур должен поймать и тизер, и ретвит анонса, и молчать на бытовых постах.
"""

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "x_announce_watch.py"
SPEC = importlib.util.spec_from_file_location("x_announce_watch", MODULE_PATH)
xaw = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(xaw)

CLAUDIA = {"handle": "claudia_popstar", "symbol": "CLAUDIA", "role": "персонаж"}


def post(pid, text, minutes_ago=5, likes=10, rts=2):
    created = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return {"id": pid, "text": text, "created_at": created.isoformat(),
            "public_metrics": {"like_count": likes, "retweet_count": rts}}


class StubX:
    def __init__(self, tweets, uid="4242"):
        self.tweets, self.uid = tweets, uid
        self.calls = 0

    def user_by_screen_name(self, handle):
        return 200, {"data": {"id": self.uid, "username": handle}}, None

    def user_tweets(self, uid, count=20):
        self.calls += 1
        return 200, {"data": self.tweets}, None


def state_for(handle, seen=(), last_alert=None):
    acc = {"user_id": "4242", "seen": list(seen),
           "last_seen_at": datetime.now(timezone.utc).isoformat()}
    if last_alert:
        acc["last_alert"] = last_alert
    return {"accounts": {handle: acc}}


def test_teaser_matches_announcement_keywords():
    found = xaw.matches("Some VERY BIG news coming soon 👀✨")
    assert "big news" in found


def test_announcement_retweet_matches():
    text = "RT @anabology: Claudia, the AI popstar, is now a voice on @Grok!"
    found = xaw.matches(text)
    assert found, "анонс о голосе в Grok должен совпасть с ключевыми словами"
    assert any("voice" in k for k in found)


def test_listing_talk_matches():
    assert "listing" in xaw.matches("Big announcement: $CLAUDIA listing on a tier-1 CEX")


def test_casual_post_does_not_match():
    assert xaw.matches("gm ☀️ another day on Solana") == []
    assert xaw.matches("") == []


def test_pick_new_returns_only_unseen_newest_first():
    posts = [post("3", "c", 1), post("2", "b", 2), post("1", "a", 3)]
    new = xaw.pick_new(posts, {"1", "2"})
    assert [p["id"] for p in new] == ["3"]


def test_first_run_is_silent_and_learns_ids(monkeypatch):
    monkeypatch.setattr(xaw, "_xweb", lambda: StubX([post("111", "Some VERY BIG news coming soon")]))
    state = {}
    assert xaw.handle_account(CLAUDIA, state, datetime.now(timezone.utc)) == []
    acc = state["accounts"]["claudia_popstar"]
    assert acc["user_id"] == "4242" and "111" in acc["seen"] and acc["last_seen_at"]


def test_new_teaser_is_reported_once(monkeypatch):
    teaser = post("111", "Some VERY BIG news coming soon 👀✨", likes=40, rts=9)
    monkeypatch.setattr(xaw, "_xweb", lambda: StubX([teaser]))
    state = state_for("claudia_popstar", seen=["100"])

    msgs = xaw.handle_account(CLAUDIA, state, datetime.now(timezone.utc))
    assert len(msgs) == 1
    assert "📣 АНОНС В X: CLAUDIA" in msgs[0]
    assert "big news" in msgs[0]
    assert "https://x.com/claudia_popstar/status/111" in msgs[0]

    # тот же пост на следующем тике — уже виден, тишина
    assert xaw.handle_account(CLAUDIA, state, datetime.now(timezone.utc)) == []


def test_old_post_is_not_dumped_after_idle(monkeypatch):
    monkeypatch.setattr(xaw, "_xweb", lambda: StubX([
        post("222", "Big news: partnership signed", minutes_ago=int((xaw.RECENT_HOURS + 2) * 60)),
    ]))
    state = state_for("claudia_popstar", seen=["100"])
    assert xaw.handle_account(CLAUDIA, state, datetime.now(timezone.utc)) == []
    assert "222" in state["accounts"]["claudia_popstar"]["seen"]   # запомнили, но не отправили


def test_cooldown_blocks_second_alert_on_same_account(monkeypatch):
    monkeypatch.setattr(xaw, "_xweb", lambda: StubX([
        post("333", "Big announcement: airdrop for holders"),
    ]))
    now = datetime.now(timezone.utc)
    state = state_for("claudia_popstar", seen=["100"], last_alert=now.isoformat())
    assert xaw.handle_account(CLAUDIA, state, now) == []


def test_main_caps_messages_per_run(monkeypatch, tmp_path, capsys):
    state_path = tmp_path / "x_announce_state.json"
    monkeypatch.setattr(xaw, "STATE_PATH", state_path)
    accounts = [{"handle": "acc%d" % i, "symbol": "T%d" % i, "role": "тест"} for i in range(4)]
    monkeypatch.setattr(xaw, "ACCOUNTS", accounts)
    monkeypatch.setattr(xaw, "_xweb", lambda: StubX([post("900", "Big news: official launch")]))
    state_path.write_text(json.dumps({
        "accounts": {a["handle"]: {"user_id": "1", "seen": ["899"],
                                   "last_seen_at": datetime.now(timezone.utc).isoformat()}
                     for a in accounts}
    }), encoding="utf-8")

    assert xaw.main() == 0
    captured = capsys.readouterr()
    assert captured.out.count("📣 АНОНС В X:") == xaw.MAX_PER_RUN == 3
    assert "отправляю первые 3" in captured.err


def test_main_is_silent_when_journal_is_unwritable(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(xaw, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(xaw, "ACCOUNTS", [CLAUDIA])
    monkeypatch.setattr(xaw, "_xweb", lambda: StubX([post("901", "Big news: launch")]))
    monkeypatch.setattr(xaw, "save_state", lambda state: False)
    monkeypatch.setattr(xaw, "handle_account", lambda cfg, state, now: ["сообщение"])
    assert xaw.main() == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "журнал не сохранён" in captured.err

# ── KOL-коллы (03.12.2026) ───────────────────────────────────────────────────
# Основание: запал JOB 01.12 19:50 — через 2 минуты после твита @BrotherMKT
# (24,5 тыс. подписчиков); вспышка 02.12 20:05–20:25 — вокруг поста
# @CookerFlips (139 тыс.) «ATH on $JOB. Called it yesterday» 20:23.
KOL = {"handle": "CookerFlips", "symbol": "JOB", "role": "KOL-колл",
       "match": "symbol", "pattern": r"\$job\b|dogwifjob"}


def test_kol_symbol_match_needs_no_announcement_words():
    assert xaw.symbol_matches(KOL, "ATH on $JOB. Called it yesterday.") == ["$job"]


def test_kol_symbol_match_accepts_project_name():
    assert xaw.symbol_matches(KOL, "dogwifjob is hiring") == ["dogwifjob"]


def test_kol_symbol_match_skips_unrelated_post():
    assert xaw.symbol_matches(KOL, "gm, solana season again") == []
    assert xaw.matches("gm, solana season again") == []


def test_kol_post_is_reported_without_keywords(monkeypatch):
    monkeypatch.setattr(xaw, "_xweb",
                        lambda: StubX([post("9", "ATH on $JOB. Called it yesterday.")]))
    state = state_for("CookerFlips")
    msgs = xaw.handle_account(KOL, state, datetime.now(timezone.utc))
    assert len(msgs) == 1
    assert "KOL-ПОСТ ПО $JOB: @CookerFlips" in msgs[0]
