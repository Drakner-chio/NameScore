"""Small web page of the bot (same port as the upload): hall of fame, judges,
the week and the rank ladder. Read only, no login – meant for the LAN."""

import html
import time

import ranks
from store import display_name, parse_key

TEXT = {
    "de": {
        "title": "NameScore", "sub": "Namen, nicht Menschen.",
        "names": "bewertete Namen", "votes": "Stimmen", "judges": "Richter", "linked": "in Discord verknüpft",
        "upload": "Letzter Upload", "never": "noch keiner", "ago": "vor {t}",
        "tab_hall": "Ruhmeshalle", "tab_judges": "Richter", "tab_week": "Woche", "tab_ranks": "Ränge", "tab_info": "Mitmachen",
        "all": "Alle", "players": "Spieler", "guilds": "Gilden", "pets": "Begleiter",
        "hall_note": "Nur Namen mit mindestens 2 Stimmen. Wer nicht bewertet werden möchte, taucht hier nicht auf.",
        "empty": "Noch nichts da – der Bot wartet auf Daten.",
        "recent": "Neu in der Ruhmeshalle",
        "judges_note": "Wie viele Namen jemand bewertet hat. 🔗 = mit Discord verknüpft.",
        "names_rated": "Namen",
        "week_votes": "neue Stimmen", "week_entries": "neue Einträge", "week_best": "Name der Woche",
        "week_judge": "Fleißigster Richter", "week_tag": "Beliebtester Tag", "week_quiet": "Diese Woche war es ruhig.",
        "ranks_note": "14 Ränge nach den alten PvP-Rängen deiner Fraktion. Jeder bewertete Name zählt einmal.",
        "horde": "Horde", "alliance": "Allianz", "faction": "Fraktion", "from": "ab", "holders": "Richter",
        "info": [
            ("Addon", "NameScore für WoW: Forever auf CurseForge oder Wago installieren und Namen per Rechtsklick bewerten."),
            ("Verknüpfen", "In Discord <code>/namescore link</code> eingeben und den Code im Spiel mit <code>/ns discord CODE</code> eintragen."),
            ("Rang-Rolle", "Die Rolle kommt, sobald der Bot-Betreuer das nächste Mal ausloggt oder <code>/reload</code> macht – dafür musst du mit ihm in Gilde, Gruppe oder Freundesliste sein."),
            ("Befehle", "<code>/namescore rank</code> · <code>top</code> · <code>name</code> · <code>week</code> · <code>unlink</code>"),
            ("Nicht bewertet werden?", "<code>/ns optout</code> im Spiel – dann taucht dein Name nirgends mehr auf."),
        ],
        "units": [(86400, "Tag", "Tagen"), (3600, "Std.", "Std."), (60, "Min.", "Min.")],
        "pet_of": "Begleiter von {o}",
    },
    "en": {
        "title": "NameScore", "sub": "Names, not people.",
        "names": "rated names", "votes": "votes", "judges": "judges", "linked": "linked in Discord",
        "upload": "Last upload", "never": "none yet", "ago": "{t} ago",
        "tab_hall": "Hall of fame", "tab_judges": "Judges", "tab_week": "Week", "tab_ranks": "Ranks", "tab_info": "Join",
        "all": "All", "players": "Players", "guilds": "Guilds", "pets": "Pets",
        "hall_note": "Only names with at least 2 votes. Players who opted out don't appear.",
        "empty": "Nothing here yet – the bot is waiting for data.",
        "recent": "New in the hall of fame",
        "judges_note": "How many names someone rated. 🔗 = linked with Discord.",
        "names_rated": "names",
        "week_votes": "new votes", "week_entries": "new entries", "week_best": "Name of the week",
        "week_judge": "Busiest judge", "week_tag": "Favourite tag", "week_quiet": "A quiet week.",
        "ranks_note": "14 ranks after the old PvP ranks of your faction. Every rated name counts once.",
        "horde": "Horde", "alliance": "Alliance", "faction": "Faction", "from": "from", "holders": "judges",
        "info": [
            ("Addon", "Install NameScore for WoW: Forever from CurseForge or Wago and rate names with a right-click."),
            ("Link", "Type <code>/namescore link</code> in Discord and enter the code in the game with <code>/ns discord CODE</code>."),
            ("Rank role", "The role arrives the next time the bot's keeper logs out or does <code>/reload</code> – you need to share a guild, group or friend list with them."),
            ("Commands", "<code>/namescore rank</code> · <code>top</code> · <code>name</code> · <code>week</code> · <code>unlink</code>"),
            ("Don't want to be rated?", "<code>/ns optout</code> in the game – your name won't appear anywhere."),
        ],
        "units": [(86400, "day", "days"), (3600, "h", "h"), (60, "min", "min")],
        "pet_of": "{o}'s pet",
    },
}

CSS = """
:root { --bg:#0b0c10; --panel:#14171b; --line:#23262c; --edge:#30343b; --ink:#eef0f4; --text:#b9bec8;
        --muted:#8a909b; --faint:#5f6570; --acc:#ffa62b; --acc-soft:rgba(255,166,43,.12); }
* { box-sizing:border-box; }
body { margin:0; background:radial-gradient(ellipse at 80% -10%, #3a2610 0%, #1c150d 30%, var(--bg) 60%) fixed, var(--bg);
       color:var(--text); font:15px/1.5 Inter, system-ui, -apple-system, "Segoe UI", sans-serif; min-height:100vh; }
.wrap { max-width:960px; margin:0 auto; padding:28px 16px 60px; }
header { display:flex; align-items:center; gap:16px; flex-wrap:wrap; }
header img { width:56px; height:56px; }
h1 { margin:0; font:700 30px/1.1 "Space Grotesk", Inter, sans-serif; color:var(--ink); letter-spacing:-.5px; }
.sub { color:var(--acc); font-size:14px; }
.stats { display:flex; flex-wrap:wrap; gap:8px; margin:22px 0 18px; }
.stat { background:var(--panel); border:1px solid var(--line); padding:8px 14px; border-radius:10px; }
.stat b { color:var(--ink); font:700 18px "Space Grotesk", Inter, sans-serif; margin-right:6px; }
.tabs { display:flex; gap:6px; flex-wrap:wrap; border-bottom:1px solid var(--line); margin-bottom:18px; }
.tabs button, .chips button { background:none; border:0; color:var(--muted); font:600 14px Inter, sans-serif; padding:10px 14px;
       cursor:pointer; border-bottom:2px solid transparent; }
.tabs button.on { color:var(--acc); border-color:var(--acc); }
.chips { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:12px; }
.chips button { border:1px solid var(--edge); border-radius:999px; padding:4px 12px; font-size:13px; }
.chips button.on { color:var(--acc); background:var(--acc-soft); border-color:rgba(255,166,43,.6); }
section { display:none; } section.on { display:block; }
.note { color:var(--muted); font-size:13px; margin:0 0 12px; }
table { width:100%; border-collapse:collapse; background:var(--panel); border:1px solid var(--line); border-radius:12px; overflow:hidden; }
td, th { padding:9px 12px; border-bottom:1px solid var(--line); text-align:left; vertical-align:middle; }
th { color:var(--acc); font:600 11px Inter, sans-serif; letter-spacing:1.2px; text-transform:uppercase; }
tr:last-child td { border-bottom:0; }
td.pos { color:var(--faint); font:600 14px "Space Grotesk", Inter, sans-serif; width:40px; }
tr.first { background:linear-gradient(90deg, var(--acc-soft), transparent 70%); } tr.first td.pos { color:var(--acc); }
td.num { text-align:right; white-space:nowrap; }
.name { color:var(--ink); font-weight:600; } .small { color:var(--muted); font-size:12.5px; }
.score { font:700 16px "Space Grotesk", Inter, sans-serif; white-space:nowrap; }
.pill { display:inline-block; font-size:11.5px; padding:1px 8px; border-radius:999px; background:#1f2228; color:var(--text); margin:2px 4px 0 0; }
.cards { display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:12px; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
.card i { display:block; font-style:normal; color:var(--acc); font-size:11px; letter-spacing:1.2px; text-transform:uppercase; margin-bottom:6px; }
.card b { color:var(--ink); font:700 20px "Space Grotesk", Inter, sans-serif; }
h3 { color:var(--ink); font:600 16px "Space Grotesk", Inter, sans-serif; margin:26px 0 10px; }
code { background:#1f2228; color:var(--acc); padding:1px 6px; border-radius:6px; font-size:13px; }
.hidden-row { display:none; }
.horde { color:#ff9a85; } .alliance { color:#8fbaff; }
footer { margin-top:40px; color:var(--faint); font-size:12px; text-align:center; }
@media (max-width:560px) { td, th { padding:8px; } .hide-sm { display:none; } h1 { font-size:24px; } }
"""

JS = """
document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('.tabs button, section').forEach(e => e.classList.remove('on'));
  b.classList.add('on'); document.getElementById(b.dataset.t).classList.add('on');
  try { localStorage.setItem('ns-tab', b.dataset.t); } catch (e) {}
});
document.querySelectorAll('.chips button').forEach(b => b.onclick = () => {
  document.querySelectorAll('.chips button').forEach(e => e.classList.remove('on')); b.classList.add('on');
  let i = 0;
  document.querySelectorAll('#hall-table tbody tr').forEach(tr => {
    const show = (b.dataset.k === 'all' || tr.dataset.k === b.dataset.k) && i < 25;
    tr.classList.toggle('hidden-row', !show);
    if (show) { i++; tr.querySelector('.pos').textContent = i; tr.classList.toggle('first', i === 1); }
  });
});
try { const t = localStorage.getItem('ns-tab'); const b = t && document.querySelector('.tabs button[data-t="' + t + '"]'); if (b) b.click(); } catch (e) {}
document.querySelector('.chips button').click();
"""

e = html.escape


def _ago(ts, T):
    if not ts:
        return T["never"]
    d = max(0, int(time.time()) - ts)
    for sec, one, many in T["units"]:
        if d >= sec:
            n = d // sec
            return T["ago"].format(t=f"{n} {one if n == 1 else many}")
    return T["ago"].format(t="< 1 " + T["units"][-1][1])


def _key_html(key, T):
    k = parse_key(key)
    if k[0] == "guild":
        return f'<span class="name">&lt;{e(k[1])}&gt;</span>'
    if k[0] == "pet":
        return f'<span class="name">{e(k[1])}</span> <span class="small">{e(T["pet_of"].format(o=display_name(k[2])))}</span>'
    return f'<span class="name">{e(display_name(k[1]))}</span>'


def _score_html(avg, lang):
    label, colour = ranks.score_rank(avg, lang)
    return f'<span class="score" style="color:#{colour:06x}">{avg:.1f}</span> <span class="small">{e(label)}</span>'


def _tags_html(tags, lang, limit=3):
    return "".join(f'<span class="pill">{e(ranks.tag_label(t, lang))} {c}</span>' for t, c in tags[:limit])


def render(store, lang):
    T = TEXT.get(lang, TEXT["en"])
    st = store.stats()
    out = [f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>NameScore</title>
<link rel="icon" href="/logo.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Space+Grotesk:wght@600;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body><div class="wrap">
<header><img src="/logo.png" alt=""><div><h1>{T['title']}</h1><div class="sub">{T['sub']}</div></div></header>
<div class="stats">
<div class="stat"><b>{st['names']}</b>{T['names']}</div><div class="stat"><b>{st['votes']}</b>{T['votes']}</div>
<div class="stat"><b>{st['judges']}</b>{T['judges']}</div><div class="stat"><b>{st['linked']}</b>{T['linked']}</div>
<div class="stat">{T['upload']}: <span class="name">{e(_ago(st['last_upload'], T))}</span></div>
</div>
<nav class="tabs"><button data-t="hall" class="on">{T['tab_hall']}</button><button data-t="judges">{T['tab_judges']}</button>
<button data-t="week">{T['tab_week']}</button><button data-t="ranks">{T['tab_ranks']}</button><button data-t="info">{T['tab_info']}</button></nav>"""]

    # hall of fame
    hall = store.hall(limit=200)
    out.append(f'<section id="hall" class="on"><p class="note">{T["hall_note"]}</p>')
    if hall:
        out.append(f'<div class="chips"><button data-k="all" class="on">{T["all"]}</button><button data-k="player">{T["players"]}</button>'
                   f'<button data-k="guild">{T["guilds"]}</button><button data-k="pet">{T["pets"]}</button></div>')
        out.append(f'<table id="hall-table"><thead><tr><th>#</th><th>Name</th><th class="hide-sm">Tags</th><th class="num">Score</th>'
                   f'<th class="num">{T["votes"]}</th></tr></thead><tbody>')
        for i, (key, avg, n, tags) in enumerate(hall, 1):
            out.append(f'<tr data-k="{parse_key(key)[0]}"><td class="pos">{i}</td><td>{_key_html(key, T)}</td>'
                       f'<td class="hide-sm">{_tags_html(tags, lang)}</td><td class="num">{_score_html(avg, lang)}</td>'
                       f'<td class="num small">{n}</td></tr>')
        out.append('</tbody></table>')
        recent = store.recent_entries(8)
        out.append(f'<h3>✨ {T["recent"]}</h3><table><tbody>')
        for key, avg, n, tags, ts in recent:
            out.append(f'<tr><td>{_key_html(key, T)}<div>{_tags_html(tags, lang, 2)}</div></td>'
                       f'<td class="num">{_score_html(avg, lang)}<div class="small">{e(_ago(ts, T))}</div></td></tr>')
        out.append('</tbody></table>')
    else:
        out.append(f'<p>{T["empty"]}</p>')
    out.append('</section>')

    # judges
    out.append(f'<section id="judges"><p class="note">{T["judges_note"]}</p>')
    top = store.top(50)
    if top:
        out.append(f'<table><thead><tr><th>#</th><th>Name</th><th class="hide-sm">{T["faction"]}</th><th class="num">{T["names_rated"]}</th></tr></thead><tbody>')
        for i, (char, n, f) in enumerate(top, 1):
            r = ranks.rank_of(n)
            colour, emoji = ranks.tier(r)
            link = " 🔗" if store.owner_of(char) else ""
            out.append(f'<tr class="{"first" if i == 1 else ""}"><td class="pos">{i}</td>'
                       f'<td><span class="name">{e(display_name(char))}</span>{link}'
                       f'<div class="small" style="color:#{colour:06x}">{emoji} {e(ranks.rank_name(r, f, lang) or "")}</div></td>'
                       f'<td class="hide-sm {"alliance" if f == "A" else "horde"} small">{T["alliance"] if f == "A" else T["horde"]}</td>'
                       f'<td class="num score">{n}</td></tr>')
        out.append('</tbody></table>')
    else:
        out.append(f'<p>{T["empty"]}</p>')
    out.append('</section>')

    # week
    w = store.week()
    out.append('<section id="week">')
    if w["votes"]:
        cards = [(T["week_votes"], str(w["votes"])), (T["week_entries"], str(w["new_entries"]))]
        out.append('<div class="cards">' + "".join(f'<div class="card"><i>{a}</i><b>{b}</b></div>' for a, b in cards) + '</div>')
        out.append('<div class="cards" style="margin-top:12px">')
        if w["best"]:
            key, avg, n, tags = w["best"]
            out.append(f'<div class="card"><i>🏅 {T["week_best"]}</i>{_key_html(key, T)}<div>{_score_html(avg, lang)}</div>'
                       f'<div>{_tags_html(tags, lang, 2)}</div></div>')
        if w["judge"]:
            name, n = w["judge"]
            out.append(f'<div class="card"><i>⚖️ {T["week_judge"]}</i><span class="name">{e(display_name(name))}</span>'
                       f'<div class="small">{n} {T["votes"]}</div></div>')
        if w["tag"]:
            tag, n = w["tag"]
            out.append(f'<div class="card"><i>🏷️ {T["week_tag"]}</i><b>{e(ranks.tag_label(tag, lang))}</b>'
                       f'<div class="small">{n}×</div></div>')
        out.append('</div>')
    else:
        out.append(f'<p>{T["week_quiet"]}</p>')
    out.append('</section>')

    # rank ladder
    ladder = store.ladder()
    out.append(f'<section id="ranks"><p class="note">{T["ranks_note"]}</p><table><thead><tr><th>#</th>'
               f'<th class="num">{T["from"]}</th><th>{T["horde"]}</th><th class="hide-sm">{T["alliance"]}</th>'
               f'<th class="num">{T["holders"]}</th></tr></thead><tbody>')
    for r in range(1, 15):
        colour, emoji = ranks.tier(r)
        out.append(f'<tr><td class="pos">{r}</td><td class="num small">{ranks.STEPS[r - 1]}</td>'
                   f'<td style="color:#{colour:06x}">{emoji} {e(ranks.rank_name(r, "H", lang))}</td>'
                   f'<td class="hide-sm" style="color:#{colour:06x}">{e(ranks.rank_name(r, "A", lang))}</td>'
                   f'<td class="num">{ladder.get(r, 0) or ""}</td></tr>')
    out.append('</tbody></table></section>')

    # info
    out.append('<section id="info"><div class="cards">')
    for title, body in T["info"]:
        out.append(f'<div class="card"><i>{e(title)}</i><div>{body}</div></div>')
    out.append('</div></section>')

    out.append(f'<footer>NameScore · <a style="color:inherit" href="https://github.com/Drakner-chio/NameScore">GitHub</a></footer>'
               f'</div><script>{JS}</script></body></html>')
    return "".join(out)
