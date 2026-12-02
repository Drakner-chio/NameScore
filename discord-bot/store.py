"""Bot data (SQLite) and the logic that turns an uploaded SavedVariables
file into judge counts and Discord links. No Discord code in here."""

import secrets
import sqlite3
import time

import ranks
from luadata import parse_saved_variables

CODE_DAYS = 7          # a link code from /namescore link is valid this long
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I


def display_name(char):
    """'Tankenstein-Eisenfaust' -> 'Tankenstein Eisenfaust'"""
    return char.replace("-", " ")


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS pending (code TEXT PRIMARY KEY, user_id INTEGER, created INTEGER);
            CREATE TABLE IF NOT EXISTS links   (char TEXT PRIMARY KEY, user_id INTEGER, linked INTEGER);
            CREATE TABLE IF NOT EXISTS judges  (char TEXT PRIMARY KEY, n INTEGER, f TEXT, updated INTEGER);
            CREATE TABLE IF NOT EXISTS shown   (user_id INTEGER PRIMARY KEY, rank INTEGER);
            CREATE TABLE IF NOT EXISTS config  (key TEXT PRIMARY KEY, value TEXT);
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
        return {"judges": len(counts), "linked": linked, "users": users}
