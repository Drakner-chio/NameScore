"""Bot data (SQLite) and the logic that turns an uploaded SavedVariables
file into judge counts and Discord links. No Discord code in here."""

import secrets
import sqlite3
import time

import ranks
from collections import Counter
from luadata import parse_saved_variables

MIN_VOTES = 2          # same as the addon: a score only counts from 2 votes
VOTE_DAYS = 183        # the addon removes votes older than 6 months, so do we
CODE_DAYS = 7          # a link code from /namescore link is valid this long
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I


def display_name(char):
    """'Tankenstein-Eisenfaust' -> 'Tankenstein Eisenfaust'"""
    return char.replace("-", " ")


def parse_key(key):
    """('player', name) / ('guild', name) / ('pet', pet, owner) – like ns.ParseKey"""
    if key.startswith("G:"):
        return ("guild", key[2:])
    if key.startswith("P:"):
        owner, _, pet = key[2:].partition(":")
        return ("pet", pet, owner)
    return ("player", key)


def owner_of_key(key):
    """Player behind a key (for opt-out); guilds have none"""
    k = parse_key(key)
    return None if k[0] == "guild" else (k[2] if k[0] == "pet" else k[1])


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS pending (code TEXT PRIMARY KEY, user_id INTEGER, created INTEGER);
            CREATE TABLE IF NOT EXISTS links   (char TEXT PRIMARY KEY, user_id INTEGER, linked INTEGER);
            CREATE TABLE IF NOT EXISTS judges  (char TEXT PRIMARY KEY, n INTEGER, f TEXT, updated INTEGER);
            CREATE TABLE IF NOT EXISTS shown   (user_id INTEGER PRIMARY KEY, rank INTEGER);
            CREATE TABLE IF NOT EXISTS config  (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS votes   (key TEXT, voter TEXT, s INTEGER, tags TEXT, ts INTEGER,
                                                PRIMARY KEY (key, voter));
            CREATE TABLE IF NOT EXISTS optout  (player TEXT PRIMARY KEY, hidden INTEGER, ts INTEGER);
        """)
        self.db.commit()

    # -- config ---------------------------------------------------------
    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM config WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO config VALUES (?, ?)", (key, str(value)))
        self.db.commit()

    # -- link codes -------------------------------------------------------
    def new_code(self, user_id):
        now = int(time.time())
        self.db.execute("DELETE FROM pending WHERE user_id = ? OR created < ?", (user_id, now - CODE_DAYS * 86400))
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            if not self.db.execute("SELECT 1 FROM pending WHERE code = ?", (code,)).fetchone():
                break
        self.db.execute("INSERT INTO pending VALUES (?, ?, ?)", (code, user_id, now))
        self.db.commit()
        return code

    def unlink(self, user_id):
        chars = [r[0] for r in self.db.execute("SELECT char FROM links WHERE user_id = ?", (user_id,))]
        self.db.execute("DELETE FROM links WHERE user_id = ?", (user_id,))
        self.db.execute("DELETE FROM shown WHERE user_id = ?", (user_id,))
        self.db.commit()
        return chars

    def chars_of(self, user_id):
        return [r[0] for r in self.db.execute("SELECT char FROM links WHERE user_id = ? ORDER BY char", (user_id,))]

    def linked_users(self):
        return [r[0] for r in self.db.execute("SELECT DISTINCT user_id FROM links")]

    def owner_of(self, char):
        row = self.db.execute("SELECT user_id FROM links WHERE char = ?", (char,)).fetchone()
        return row[0] if row else None

    # -- judges -----------------------------------------------------------
    def judge(self, char):
        row = self.db.execute("SELECT n, f FROM judges WHERE char = ?", (char,)).fetchone()
        return (row[0], row[1]) if row else (0, "H")

    def best_of(self, user_id):
        """(count, faction, char) of the user's character with the most rated names"""
        best = (0, "H", None)
        for char in self.chars_of(user_id):
            n, f = self.judge(char)
            if best[2] is None or n > best[0]:
                best = (n, f, char)
        return best

    def top(self, limit=10):
        return self.db.execute("SELECT char, n, f FROM judges WHERE n > 0 ORDER BY n DESC, char LIMIT ?",
                               (limit,)).fetchall()

    def shown_rank(self, user_id):
        row = self.db.execute("SELECT rank FROM shown WHERE user_id = ?", (user_id,)).fetchone()
        return row[0] if row else None

    def set_shown_rank(self, user_id, rank):
        self.db.execute("INSERT OR REPLACE INTO shown VALUES (?, ?)", (user_id, rank))
        self.db.commit()

    def clear_shown(self, user_id):
        self.db.execute("DELETE FROM shown WHERE user_id = ?", (user_id,))
        self.db.commit()

    def set_count(self, char, n, faction="H"):
        """Manual correction by an admin"""
        self.db.execute("INSERT OR REPLACE INTO judges VALUES (?, ?, ?, ?)", (char, int(n), faction, int(time.time())))
        self.db.commit()

    # -- name scores ------------------------------------------------------
    def is_hidden(self, key):
        owner = owner_of_key(key)
        if not owner:
            return False
        row = self.db.execute("SELECT hidden FROM optout WHERE lower(player) = lower(?)", (owner,)).fetchone()
        return bool(row and row[0])

    def _vote_count(self, key):
        return self.db.execute("SELECT COUNT(*) FROM votes WHERE key = ? AND s > 0", (key,)).fetchone()[0]

    def score(self, key):
        """(average 1..10, votes, [(tag, count), …]) or None; None as well for opted-out players"""
        if self.is_hidden(key):
            return None
        rows = self.db.execute("SELECT s, tags FROM votes WHERE key = ? AND s > 0", (key,)).fetchall()
        if not rows:
            return None
        tags = Counter(t for _, tg in rows for t in (tg or "").split(",") if t)
        return sum(r[0] for r in rows) / len(rows), len(rows), tags.most_common()

    def find(self, query, limit=5):
        """Keys matching a name typed in Discord: full name, first name, guild or pet name"""
        q = query.strip().lower().replace(" ", "-")
        if not q:
            return []
        found = []
        for (key,) in self.db.execute("SELECT DISTINCT key FROM votes WHERE s > 0"):
            k = parse_key(key)
            kl = key.lower()
            if k[0] == "player":
                hit = kl == q or kl.startswith(q + "-")
            elif k[0] == "guild":
                hit = k[1].lower().replace(" ", "-") == q
            else:
                hit = k[1].lower().replace(" ", "-") == q
            if hit:
                found.append(key)
        found.sort(key=lambda key: -self._vote_count(key))
        return found[:limit]

    def hall(self, kind=None, limit=25):
        """Best rated names with a score: [(key, avg, votes, tags)] – kind = player/guild/pet or None"""
        out = []
        for (key,) in self.db.execute("SELECT DISTINCT key FROM votes WHERE s > 0"):
            if kind and parse_key(key)[0] != kind:
                continue
            sc = self.score(key)
            if sc and sc[1] >= MIN_VOTES:
                out.append((key, sc[0], sc[1], sc[2]))
        out.sort(key=lambda e: (-e[1], -e[2], e[0].lower()))
        return out[:limit]

    def recent_entries(self, limit=10):
        """Names that most recently got their score: [(key, avg, votes, tags, since ts)]"""
        out = []
        for (key,) in self.db.execute("SELECT DISTINCT key FROM votes WHERE s > 0"):
            sc = self.score(key)
            if not sc or sc[1] < MIN_VOTES:
                continue
            ts = [r[0] for r in self.db.execute("SELECT ts FROM votes WHERE key = ? AND s > 0 ORDER BY ts", (key,))]
            out.append((key, sc[0], sc[1], sc[2], ts[MIN_VOTES - 1]))
        out.sort(key=lambda e: -e[4])
        return out[:limit]

    def stats(self):
        q = self.db.execute
        return {
            "names": q("SELECT COUNT(DISTINCT key) FROM votes WHERE s > 0").fetchone()[0],
            "votes": q("SELECT COUNT(*) FROM votes WHERE s > 0").fetchone()[0],
            "judges": q("SELECT COUNT(*) FROM judges WHERE n > 0").fetchone()[0],
            "linked": q("SELECT COUNT(DISTINCT user_id) FROM links").fetchone()[0],
            "last_upload": int(self.get("last_upload", 0)),
        }

    def ladder(self):
        """How many judges sit on each rank: {rank: count}"""
        counts = Counter(ranks.rank_of(n) for (n,) in self.db.execute("SELECT n FROM judges WHERE n > 0"))
        return counts

    def week(self, now=None):
        """Numbers for the weekly recap (last 7 days); opted-out players are left out"""
        now = now or int(time.time())
        since = now - 7 * 86400
        rows = [r for r in self.db.execute("SELECT key, voter, s, tags FROM votes WHERE s > 0 AND ts >= ?", (since,))
                if not self.is_hidden(r[0])]
        judges = Counter(r[1] for r in rows)
        tags = Counter(t for r in rows for t in (r[3] or "").split(",") if t)
        best = None
        for key in {r[0] for r in rows}:
            sc = self.score(key)
            if sc and sc[1] >= MIN_VOTES and (best is None or (sc[0], sc[1]) > (best[1], best[2])):
                best = (key, sc[0], sc[1], sc[2])
        # names that got their score (2nd vote) this week
        new_entries = 0
        for (key,) in self.db.execute("SELECT DISTINCT key FROM votes WHERE s > 0 AND ts >= ?", (since,)):
            ts = [r[0] for r in self.db.execute("SELECT ts FROM votes WHERE key = ? AND s > 0 ORDER BY ts", (key,))]
            if len(ts) >= MIN_VOTES and ts[MIN_VOTES - 1] >= since and not self.is_hidden(key):
                new_entries += 1
        return {"votes": len(rows), "best": best, "judge": judges.most_common(1)[0] if judges else None,
                "tag": tags.most_common(1)[0] if tags else None, "new_entries": new_entries}

    def _merge_votes(self, data, now):
        """Takes over newer votes and opt-outs; returns the keys that just reached MIN_VOTES"""
        before = {}
        changed = set()
        for key, voters in (data.get("votes") or {}).items():
            if not isinstance(voters, dict):
                continue
            key = str(key)
            for voter, v in voters.items():
                if not isinstance(v, dict) or not isinstance(v.get("s"), (int, float)):
                    continue
                ts = int(v.get("ts") or 0)
                if ts < now - VOTE_DAYS * 86400:
                    continue
                row = self.db.execute("SELECT ts FROM votes WHERE key = ? AND voter = ?", (key, str(voter))).fetchone()
                if row and row[0] >= ts:
                    continue
                if key not in before:
                    before[key] = self._vote_count(key)
                tags = v.get("tags") if isinstance(v.get("tags"), dict) else {}
                s = max(0, min(10, int(v["s"])))
                self.db.execute("INSERT OR REPLACE INTO votes VALUES (?, ?, ?, ?, ?)",
                                (key, str(voter), s, ",".join(sorted(str(t) for t, on in tags.items() if on)), ts))
                changed.add(key)

        for player, o in (data.get("optout") or {}).items():
            if isinstance(o, dict):
                ts = int(o.get("ts") or 0)
                row = self.db.execute("SELECT ts FROM optout WHERE player = ?", (str(player),)).fetchone()
                if not row or ts > row[0]:
                    self.db.execute("INSERT OR REPLACE INTO optout VALUES (?, ?, ?)", (str(player), 1 if o.get("on") else 0, ts))
        # the uploader's own characters follow their own setting
        own_hidden = 1 if (data.get("settings") or {}).get("optOut") else 0
        for char in (data.get("chars") or {}):
            self.db.execute("INSERT OR REPLACE INTO optout VALUES (?, ?, ?)", (str(char), own_hidden, now))

        self.db.execute("DELETE FROM votes WHERE ts < ?", (now - VOTE_DAYS * 86400,))
        return [k for k in changed if before.get(k, 0) < MIN_VOTES <= self._vote_count(k) and not self.is_hidden(k)]

    # -- upload -----------------------------------------------------------
    def process_upload(self, text):
        """Reads a NameScore.lua SavedVariables file.
        Returns {"judges": n, "linked": [(user_id, char)], "users": {user ids whose rank may have changed}}"""
        data = parse_saved_variables(text).get("NameScoreDB")
        if not isinstance(data, dict):
            raise ValueError("no NameScoreDB in file")
        now = int(time.time())
        counts = {}   # char -> (n, faction)

        for char, j in (data.get("judges") or {}).items():
            if isinstance(j, dict) and isinstance(j.get("n"), (int, float)) and 0 < j["n"] <= 100000:
                counts[str(char)] = (int(j["n"]), "A" if j.get("f") == "A" else "H")

        # The uploader's own characters (unless they hid themselves from the judges list)
        settings = data.get("settings") or {}
        if settings.get("showInJudges", True) is not False:
            chars = data.get("chars") or {}
            for char, keys in (data.get("rated") or {}).items():
                if isinstance(keys, dict) and keys:
                    f = (chars.get(char) or {}).get("f", "H")
                    counts[str(char)] = (len(keys), "A" if f == "A" else "H")

        new_entries = self._merge_votes(data, now)
        if self.get("hall_seeded") is None:
            # first upload ever: everything is "new" – don't flood the channel
            self.set("hall_seeded", 1)
            new_entries = []

        users = set()
        for char, (n, f) in counts.items():
            old_n, _ = self.judge(char)
            # Counts never go down: someone else's upload may simply be older
            self.db.execute("INSERT OR REPLACE INTO judges VALUES (?, ?, ?, ?)", (char, max(n, old_n), f, now))
            if n > old_n:
                owner = self.owner_of(char)
                if owner:
                    users.add(owner)

        linked = []
        for char, link in (data.get("links") or {}).items():
            code = isinstance(link, dict) and str(link.get("c", "")).upper()
            if not code:
                continue
            row = self.db.execute("SELECT user_id FROM pending WHERE code = ? AND created >= ?",
                                  (code, now - CODE_DAYS * 86400)).fetchone()
            if row:
                self.db.execute("INSERT OR REPLACE INTO links VALUES (?, ?, ?)", (str(char), row[0], now))
                self.db.execute("DELETE FROM pending WHERE code = ?", (code,))
                linked.append((row[0], str(char)))
                users.add(row[0])
        self.db.commit()
        self.set("last_upload", now)
        return {"judges": len(counts), "linked": linked, "users": users, "new_entries": new_entries}
