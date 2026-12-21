import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import ranks  # noqa: E402
from luadata import parse_saved_variables  # noqa: E402
from store import Store  # noqa: E402

HERE = os.path.dirname(__file__)
SAMPLE = open(os.path.join(HERE, "sample_NameScore.lua"), encoding="utf-8").read()
fails = 0


def check(name, ok, info=""):
    global fails
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"  -> {info}"))
    fails += 0 if ok else 1


db = parse_saved_variables(SAMPLE)["NameScoreDB"]
check("nested tables", db["votes"]["Gandalf-Grau"]["Drakner-Beansen"]["tags"]["lore"] is True)
check("escaped quotes in keys", 'P:Pfeil-Bogen:Fluffy "McFangs"' in db["rated"]["Drakner-Beansen"])
check("arrays, escapes, floats", db["list"] == ["a", "b\\c\n", -1500.0], db["list"])
check("umlauts", "Fleißig-Biene" in db["judges"])
check("floats", db["minimap"]["minimapPos"] == 212.5)

check("rank steps", [ranks.rank_of(n) for n in (0, 1, 4, 5, 999, 1000, 5000)] == [0, 1, 1, 2, 13, 14, 14])
check("role names", ranks.role_name(7, "H", "de") == "🗡️ Blutgardist der Wortspiele", ranks.role_name(7, "H", "de"))
check("28 distinct role names + 6 old ones", len(ranks.all_role_names("de")) == 34, len(ranks.all_role_names("de")))
check("renamed roles map", ranks.legacy_roles("de") == {"🛡️ Zornbringer der Lettern": "🛡️ Zornbringer der Rufnamen",
      "🛡️ Kürassier der Lettern": "🛡️ Kürassier der Rufnamen", "⚔️ Kriegsherr der Nomenklatur": "⚔️ Kriegsherr der Namensgebung",
      "⚔️ Marschall der Nomenklatur": "⚔️ Marschall der Namensgebung",
      "🗡️ Steinwache der Spitznamen": "🗡️ Steingardist der Spitznamen", "🗡️ Blutwache der Wortspiele": "🗡️ Blutgardist der Wortspiele"}, ranks.legacy_roles("de"))
check("old role names still recognised", "🛡️ Zornbringer der Lettern" in ranks.all_role_names("de"))
check("next step", ranks.next_step(3) == (2, 2) and ranks.next_step(1000) is None)

with tempfile.TemporaryDirectory() as tmp:
    st = Store(os.path.join(tmp, "t.db"))
    code = st.new_code(111)
    check("code format", len(code) == 6 and code.isalnum())
    code2 = st.new_code(111)
    check("new code replaces old", st.db.execute("SELECT COUNT(*) FROM pending WHERE user_id = 111").fetchone()[0] == 1)
    r = st.process_upload(SAMPLE.replace("PLACEHOLDER", code2.lower()))
    check("judges imported (2 others + 2 own chars)", r["judges"] == 4, r)
    check("absurd count ignored", st.judge("Lügen-Baron") == (0, "H"))
    check("own char counted from rated", st.judge("Drakner-Beansen") == (3, "H"))
    check("own alt faction", st.judge("Twinki-Beansen") == (1, "A"))
    check("code links character (case-insensitive)", r["linked"] == [(111, "Fleißig-Biene")], r["linked"])
    check("code used up", st.db.execute("SELECT COUNT(*) FROM pending").fetchone()[0] == 0)
    check("best char of user", st.best_of(111) == (52, "H", "Fleißig-Biene"))
    r = st.process_upload(SAMPLE.replace('["n"] = 52', '["n"] = 40'))
    check("counts never go down", st.judge("Fleißig-Biene")[0] == 52)
    check("no rank change -> no users", r["users"] == set(), r["users"])
    r = st.process_upload(SAMPLE.replace('["n"] = 52', '["n"] = 80'))
    check("higher count -> owner flagged", r["users"] == {111}, r["users"])
    check("top list", st.top(2)[0][0] == "Fleißig-Biene")
    hidden = SAMPLE.replace('["showInJudges"] = true', '["showInJudges"] = false')
    st2 = Store(os.path.join(tmp, "t2.db"))
    st2.process_upload(hidden)
    check("hidden uploader not listed", st2.judge("Drakner-Beansen") == (0, "H"))
    check("unlink", st.unlink(111) == ["Fleißig-Biene"] and st.best_of(111)[2] is None)
    try:
        st.process_upload("Other = { }")
        check("file without NameScoreDB rejected", False)
    except ValueError:
        check("file without NameScoreDB rejected", True)

print("failed:", fails)
sys.exit(1 if fails else 0)
