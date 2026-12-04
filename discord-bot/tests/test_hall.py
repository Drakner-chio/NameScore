"""Name scores, new hall entries, search and weekly recap (store + bot texts)."""
import asyncio
import os
import sys
import tempfile
import time

tmp = tempfile.mkdtemp()
os.environ.update(DISCORD_TOKEN="x", GUILD_ID="1", UPLOAD_TOKEN="secret", DATA_DIR=tmp, ANNOUNCE_CHANNEL_ID="9")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot  # noqa: E402
from store import Store  # noqa: E402

NOW = int(time.time())
fails = 0


def check(name, ok, info=""):
    global fails
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"  -> {info}"))
    fails += 0 if ok else 1


def sv(votes, optout=None, opt_self=False, chars=("Ich-Selbst",)):
    """Builds a NameScore.lua like WoW writes it. votes: {key: {voter: (s, [tags], age_days)}}"""
    out = ['NameScoreDB = {', '["votes"] = {']
    for key, voters in votes.items():
        out.append(f'["{key}"] = {{')
        for voter, (s, tags, age) in voters.items():
            tg = "".join(f'["{t}"] = true,\n' for t in tags)
            out.append(f'["{voter}"] = {{\n["s"] = {s},\n["tags"] = {{\n{tg}}},\n["ts"] = {NOW - int(age * 86400)},\n}},')
        out.append('},')
    out.append('},')
    out.append('["optout"] = {')
    for p, (on, age) in (optout or {}).items():
        out.append(f'["{p}"] = {{\n["on"] = {"true" if on else "false"},\n["ts"] = {NOW - int(age * 86400)},\n}},')
    out.append('},')
    out.append(f'["settings"] = {{\n["optOut"] = {"true" if opt_self else "false"},\n}},')
    out.append('["chars"] = {' + "".join(f'["{c}"] = {{ ["f"] = "H", }},' for c in chars) + '},')
    out.append('}')
    return "\n".join(out)


st = Store(os.path.join(tmp, "h.db"))
base = {
    "Tanken-Stein": {"A-a": (10, ["lustig", "kreativ"], 1), "B-b": (9, ["lustig"], 2)},
    "Alt-Name": {"A-a": (6, [], 30), "B-b": (6, [], 31)},
    "G:Kein Plan": {"A-a": (8, ["wortspiel"], 2)},
    "P:Jäger-Mann:Fluffy": {"A-a": (8, ["cute"], 1)},
    "Ver-Steckt": {"A-a": (10, [], 1), "B-b": (10, [], 1)},
}
r = st.process_upload(sv(base, optout={"Ver-Steckt": (True, 1)}))
check("first upload seeds silently", r["new_entries"] == [], r["new_entries"])
sc = st.score("Tanken-Stein")
check("score = average", abs(sc[0] - 9.5) < 1e-9 and sc[1] == 2, sc)
check("top tags", sc[2][0] == ("lustig", 2), sc[2])
check("opted out hidden", st.score("Ver-Steckt") is None and st.is_hidden("Ver-Steckt"))

more = {k: dict(v) for k, v in base.items()}
more["G:Kein Plan"]["C-c"] = (9, ["wortspiel", "episch"], 0)
more["P:Jäger-Mann:Fluffy"]["C-c"] = (7, ["cute"], 0)
more["Tanken-Stein"]["C-c"] = (10, [], 0)
more["Ver-Steckt"]["C-c"] = (10, [], 0)
r = st.process_upload(sv(more, optout={"Ver-Steckt": (True, 1)}))
check("guild + pet reach 2 votes -> new entries", sorted(r["new_entries"]) == ["G:Kein Plan", "P:Jäger-Mann:Fluffy"],
      r["new_entries"])
r = st.process_upload(sv(more, optout={"Ver-Steckt": (True, 1)}))
check("same upload again -> nothing new", r["new_entries"] == [])
older = {k: dict(v) for k, v in more.items()}
older["Tanken-Stein"]["A-a"] = (2, [], 5)   # older version of a vote must not win
st.process_upload(sv(older))
check("older vote doesn't overwrite newer", st.score("Tanken-Stein")[0] > 9)
st.process_upload(sv(more, optout={"Ver-Steckt": (False, 0)}))
check("newer opt-in shows again", st.score("Ver-Steckt") is not None)
st.process_upload(sv(more, optout={"Ver-Steckt": (True, 5)}))
check("older opt-out doesn't win", st.score("Ver-Steckt") is not None)
st.process_upload(sv(more, opt_self=True, chars=("Tanken-Stein",)))
check("uploader's own opt-out hides own char", st.score("Tanken-Stein") is None)
st.process_upload(sv(more, opt_self=False, chars=("Tanken-Stein",)))

check("find by first name", st.find("tanken") == ["Tanken-Stein"], st.find("tanken"))
check("find by full name with space", st.find("Tanken Stein") == ["Tanken-Stein"])
check("find guild", st.find("kein plan") == ["G:Kein Plan"])
check("find pet", st.find("Fluffy") == ["P:Jäger-Mann:Fluffy"])
check("find nothing", st.find("Niemand") == [])

w = st.week()
check("week: votes counted (old ones not)", w["votes"] == 10, w)
check("week: name of the week", w["best"][0] in ("Ver-Steckt", "Tanken-Stein"), w["best"])
check("week: busiest judge", w["judge"][0] in ("A-a", "C-c"), w["judge"])
check("week: favourite tag", w["tag"] in (("lustig", 2), ("cute", 2), ("wortspiel", 2)), w["tag"])
check("week: new entries", w["new_entries"] >= 3, w["new_entries"])
st.process_upload(sv(more, optout={"Ver-Steckt": (True, -0.001)}))
check("week: opted out not name of the week", st.week()["best"][0] == "Tanken-Stein", st.week()["best"])

# bot texts
bot.store = st
check("pet display", bot.key_name("P:Jäger-Mann:Fluffy") == "**Fluffy** (Begleiter von Jäger Mann)", bot.key_name("P:Jäger-Mann:Fluffy"))
check("guild display", bot.key_name("G:Kein Plan") == "**<Kein Plan>**")
line = bot.entry_line("G:Kein Plan", st.score("G:Kein Plan"))
check("new entry line", "Episch 8.5" in line and "Wortspiel" in line, line)
embed, _ = bot.week_embed()
check("week embed", "Name der Woche" in embed.description and "Tanken Stein" in embed.description, embed.description)


class Ch:
    def __init__(self):
        self.msgs = []

    async def send(self, text, **kw):
        self.msgs.append(text)


class G:
    def __init__(self):
        self.ch = Ch()

    def get_channel(self, cid):
        return self.ch


g = G()
asyncio.run(bot.post_new_entries(g, ["G:Kein Plan", "P:Jäger-Mann:Fluffy"]))
check("up to 5 entries posted one by one", len(g.ch.msgs) == 2 and "Kein Plan" in g.ch.msgs[0], g.ch.msgs)
g = G()
asyncio.run(bot.post_new_entries(g, ["G:Kein Plan", "P:Jäger-Mann:Fluffy", "Tanken-Stein", "Alt-Name",
                                     "Ver-Steckt", "Tanken-Stein"]))
check("hidden entries never posted", all("Ver Steckt" not in m for m in g.ch.msgs), g.ch.msgs)

import web  # noqa: E402
page = web.render(st, "de")
check("web page lists names", "Tanken Stein" in page and "&lt;Kein Plan&gt;" in page)
check("web page hides opted-out", "Ver Steckt" not in page)
st.process_upload(sv({"<script>-x": {"A-a": (9, [], 0), "B-b": (9, [], 0)}}))
check("web page escapes names", "<script>-x" not in web.render(st, "en") and "&lt;script&gt;" in web.render(st, "en"))

print("failed:", fails)
sys.exit(1 if fails else 0)
