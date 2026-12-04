"""NameScore Discord bot: gives members a role for their NameScore judge rank.

The game can't talk to the internet, so the uploader on one player's PC sends
their NameScore.lua SavedVariables to /upload after each logout or /reload.
"""

import asyncio
import datetime
import logging
import os
from zoneinfo import ZoneInfo

import discord
from aiohttp import web
from discord import app_commands
from discord.ext import tasks

import ranks
import web as page
from store import MIN_VOTES, Store, display_name, parse_key

log = logging.getLogger("namescore")

TOKEN = os.environ["DISCORD_TOKEN"]
GUILD_ID = int(os.environ["GUILD_ID"])
UPLOAD_TOKEN = os.environ["UPLOAD_TOKEN"]
LANG = os.environ.get("LANG_RANKS", "de")
HOIST_FROM = int(os.environ.get("HOIST_FROM", "10"))      # show these ranks separately in the member list
PORT = int(os.environ.get("PORT", "8787"))
DATA_DIR = os.environ.get("DATA_DIR", "/data")
MAX_UPLOAD = 20 * 1024 * 1024
TZ = ZoneInfo(os.environ.get("TZ", "Europe/Berlin"))
RECAP_DAY = int(os.environ.get("RECAP_DAY", "6"))      # 0 = Monday … 6 = Sunday; -1 = off
RECAP_HOUR = int(os.environ.get("RECAP_HOUR", "19"))

TEXT = {
    "de": {
        "link": "Dein Code: **{code}**\nGib im Spiel mit dem Charakter, den du verknüpfen willst, ein:\n```/ns discord {code}```"
                "Dein Rang erscheint hier, sobald der Bot-Betreuer das nächste Mal ausloggt oder `/reload` macht. "
                "Der Code gilt 7 Tage, mehrere Charaktere gehen auch (einfach nochmal `/namescore link`).",
        "linked_dm": "✅ **{char}** ist jetzt mit deinem Discord verknüpft.",
        "unlinked": "Verknüpfung gelöst ({chars}). Deine Rang-Rolle ist entfernt.",
        "not_linked": "Noch kein Charakter verknüpft – starte mit `/namescore link`.",
        "rank": "{icon} **{who}** – {rank} · {n} Namen bewertet{next}",
        "next": "\nNoch {missing} bis {name}",
        "no_rank": "**{who}** hat noch keinen Richterrang ({n} Namen bewertet).",
        "top_title": "🏆 Die fleißigsten Richter",
        "top_empty": "Noch keine Daten – der Bot wartet auf den ersten Upload.",
        "rankup": "🎖️ {mention} ist jetzt **{rank}**! ({n} Namen bewertet mit {char})",
        "new_link": "👋 {mention} ist als **{char}** dabei – {rank}.",
        "channel_set": "Aufstiege werden jetzt in {channel} gepostet.",
        "set_done": "{char}: {n} Namen gesetzt.",
        "refreshed": "Rollen aktualisiert ({n} Mitglieder).",
        "new_entry": "✨ Neu in der Ruhmeshalle: {name} – **{rank} {score:.1f}**{tags}",
        "new_entries": "✨ **{n} neue Einträge** in der Ruhmeshalle, darunter:",
        "pet_of": "{pet} (Begleiter von {owner})",
        "guild": "<{name}>",
        "not_found": "Keinen bewerteten Namen „{q}“ gefunden.",
        "hidden": "möchte nicht bewertet werden",
        "too_few": "zu wenige Stimmen ({n}/{min})",
        "votes": "{n} Stimmen",
        "week_title": "📅 Die Woche bei NameScore",
        "week_votes": "**{n}** neue Stimmen · **{e}** neue Einträge in der Ruhmeshalle",
        "week_best": "🏅 **Name der Woche:** {name} – {rank} {score:.1f}{tags}",
        "week_judge": "⚖️ **Fleißigster Richter:** {name} ({n} Stimmen)",
        "week_tag": "🏷️ **Beliebtester Tag:** {tag} ({n}×)",
        "week_quiet": "Diese Woche war es ruhig – keine neuen Stimmen.",
    },
    "en": {
        "link": "Your code: **{code}**\nIn the game, on the character you want to link, type:\n```/ns discord {code}```"
                "Your rank appears here the next time the bot's keeper logs out or does `/reload`. "
                "The code is valid for 7 days; more characters work too (just `/namescore link` again).",
        "linked_dm": "✅ **{char}** is now linked with your Discord.",
        "unlinked": "Unlinked ({chars}). Your rank role was removed.",
        "not_linked": "No character linked yet – start with `/namescore link`.",
        "rank": "{icon} **{who}** – {rank} · {n} names rated{next}",
        "next": "\n{missing} more to {name}",
        "no_rank": "**{who}** has no judge rank yet ({n} names rated).",
        "top_title": "🏆 Top judges",
        "top_empty": "No data yet – the bot is waiting for the first upload.",
        "rankup": "🎖️ {mention} is now **{rank}**! ({n} names rated with {char})",
        "new_link": "👋 {mention} joined as **{char}** – {rank}.",
        "channel_set": "Rank-ups are now posted in {channel}.",
        "set_done": "{char}: set to {n} names.",
        "refreshed": "Roles updated ({n} members).",
        "new_entry": "✨ New in the hall of fame: {name} – **{rank} {score:.1f}**{tags}",
        "new_entries": "✨ **{n} new entries** in the hall of fame, among them:",
        "pet_of": "{pet} ({owner}'s pet)",
        "guild": "<{name}>",
        "not_found": "No rated name \"{q}\" found.",
        "hidden": "doesn't want to be rated",
        "too_few": "too few votes ({n}/{min})",
        "votes": "{n} votes",
        "week_title": "📅 The week at NameScore",
        "week_votes": "**{n}** new votes · **{e}** new entries in the hall of fame",
        "week_best": "🏅 **Name of the week:** {name} – {rank} {score:.1f}{tags}",
        "week_judge": "⚖️ **Busiest judge:** {name} ({n} votes)",
        "week_tag": "🏷️ **Favourite tag:** {tag} ({n}×)",
        "week_quiet": "A quiet week – no new votes.",
    },
}
T = TEXT.get(LANG, TEXT["en"])

store = Store(os.path.join(DATA_DIR, "namescore.db"))
intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)
group = app_commands.Group(name="namescore", description="NameScore judge ranks")
role_lock = asyncio.Lock()


# ---------------------------------------------------------------- roles
async def get_role(guild, rank, faction):
    name = ranks.role_name(rank, faction, LANG)
    role = discord.utils.get(guild.roles, name=name)
    if role is None:
        colour, _ = ranks.tier(rank)
        role = await guild.create_role(name=name, colour=discord.Colour(colour), hoist=rank >= HOIST_FROM,
                                       mentionable=False, reason="NameScore judge rank")
    return role


async def update_member(guild, user_id, announce=True):
    """Gives the member the role of their best linked character. Returns True if it changed."""
    try:
        member = guild.get_member(user_id) or await guild.fetch_member(user_id)
    except discord.NotFound:
        return False
    n, f, char = store.best_of(user_id)
    rank = ranks.rank_of(n)
    ours = ranks.all_role_names(LANG)
    want = await get_role(guild, rank, f) if rank > 0 else None
    remove = [r for r in member.roles if r.name in ours and r != want]
    if remove:
        await member.remove_roles(*remove, reason="NameScore judge rank")
    if want and want not in member.roles:
        await member.add_roles(want, reason="NameScore judge rank")

    before = store.shown_rank(user_id)
    if char is None:          # nothing linked (any more)
        store.clear_shown(user_id)
        return before is not None
    store.set_shown_rank(user_id, rank)
    if announce and char and rank > 0 and before is not None and rank > before:
        await post(guild, T["rankup"].format(mention=member.mention, rank=ranks.rank_name(rank, f, LANG),
                                             n=n, char=display_name(char)))
    return before != rank


async def post(guild, text):
    channel_id = store.get("channel") or os.environ.get("ANNOUNCE_CHANNEL_ID")
    channel = channel_id and guild.get_channel(int(channel_id))
    if channel:
        try:
            await channel.send(text, allowed_mentions=discord.AllowedMentions(users=False))
        except discord.HTTPException as e:
            log.warning("could not post: %s", e)


def rank_text(who, n, f):
    r = ranks.rank_of(n)
    if r == 0:
        return T["no_rank"].format(who=who, n=n)
    nxt = ranks.next_step(n)
    next_txt = T["next"].format(missing=nxt[0], name=ranks.rank_name(nxt[1], f, LANG)) if nxt else ""
    return T["rank"].format(icon=ranks.tier(r)[1], who=who, rank=ranks.rank_name(r, f, LANG), n=n, next=next_txt)


def key_name(key, bold=True):
    k = parse_key(key)
    b = (lambda x: f"**{x}**") if bold else (lambda x: x)
    if k[0] == "guild":
        return b(T["guild"].format(name=k[1]))
    if k[0] == "pet":
        return T["pet_of"].format(pet=b(k[1]), owner=display_name(k[2]))
    return b(display_name(k[1]))


def tags_text(tags, limit=2):
    if not tags:
        return ""
    return " · " + ", ".join(ranks.tag_label(t, LANG) for t, _ in tags[:limit])


def entry_line(key, sc):
    label, _ = ranks.score_rank(sc[0], LANG)
    return T["new_entry"].format(name=key_name(key), rank=label, score=sc[0], tags=tags_text(sc[2]))


async def post_new_entries(guild, keys):
    scored = [(k, store.score(k)) for k in dict.fromkeys(keys)]
    scored = [(k, sc) for k, sc in scored if sc]
    if not scored:
        return
    scored.sort(key=lambda e: (-e[1][0], -e[1][1]))
    if len(scored) <= 5:
        for k, sc in scored:
            await post(guild, entry_line(k, sc))
    else:
        lines = [T["new_entries"].format(n=len(scored))]
        for k, sc in scored[:3]:
            label, _ = ranks.score_rank(sc[0], LANG)
            lines.append(f"• {key_name(k)} – **{label} {sc[0]:.1f}**{tags_text(sc[2])}")
        await post(guild, "\n".join(lines))


def week_embed():
    w = store.week()
    embed = discord.Embed(title=T["week_title"], colour=0xFFA62B)
    if w["votes"] == 0:
        embed.description = T["week_quiet"]
        return embed, w
    lines = [T["week_votes"].format(n=w["votes"], e=w["new_entries"])]
    if w["best"]:
        key, avg, n, tags = w["best"]
        label, colour = ranks.score_rank(avg, LANG)
        embed.colour = colour
        lines.append(T["week_best"].format(name=key_name(key), rank=label, score=avg, tags=tags_text(tags)))
    if w["judge"]:
        name, n = w["judge"]
        jn, f = store.judge(name)
        r = ranks.rank_of(jn)
        icon = f"{ranks.tier(r)[1]} " if r else ""
        lines.append(T["week_judge"].format(name=f"{icon}**{display_name(name)}**", n=n))
    if w["tag"]:
        tag, n = w["tag"]
        lines.append(T["week_tag"].format(tag=ranks.tag_label(tag, LANG), n=n))
    embed.description = "\n".join(lines)
    return embed, w


@tasks.loop(minutes=5)
async def weekly_recap():
    if RECAP_DAY < 0:
        return
    now = datetime.datetime.now(TZ)
    week = now.strftime("%G-%V")
    if now.weekday() != RECAP_DAY or now.hour < RECAP_HOUR or store.get("recap_week") == week:
        return
    guild = client.get_guild(GUILD_ID)
    channel_id = store.get("channel") or os.environ.get("ANNOUNCE_CHANNEL_ID")
    channel = guild and channel_id and guild.get_channel(int(channel_id))
    if not channel:
        return
    embed, w = week_embed()
    store.set("recap_week", week)
    if w["votes"] > 0:
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())


# ---------------------------------------------------------------- upload
async def handle_upload(request):
    if request.headers.get("Authorization") != f"Bearer {UPLOAD_TOKEN}":
        return web.json_response({"error": "unauthorized"}, status=401)
    text = (await request.read()).decode("utf-8", errors="replace")
    try:
        result = store.process_upload(text)
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)

    guild = client.get_guild(GUILD_ID)
    changed = 0
    if guild:
        async with role_lock:
            new_users = {uid for uid, _ in result["linked"]}
            for uid, char in result["linked"]:
                n, f = store.judge(char)
                try:
                    user = await client.fetch_user(uid)
                    await user.send(T["linked_dm"].format(char=display_name(char)))
                except discord.HTTPException:
                    pass
                first = store.shown_rank(uid) is None
                changed += await update_member(guild, uid, announce=not first)
                if first:
                    member = guild.get_member(uid)
                    r = ranks.rank_of(n)
                    if member:
                        await post(guild, T["new_link"].format(mention=member.mention, char=display_name(char),
                                                               rank=ranks.rank_name(r, f, LANG) or "–"))
            for uid in result["users"] - new_users:
                changed += await update_member(guild, uid)
        await post_new_entries(guild, result["new_entries"])
    log.info("upload: %d judges, %d new links, %d roles changed, %d new hall entries", result["judges"],
             len(result["linked"]), changed, len(result["new_entries"]))
    return web.json_response({"judges": result["judges"], "linked": len(result["linked"]), "roles_changed": changed})


async def handle_health(_request):
    return web.Response(text="ok")


async def handle_page(_request):
    return web.Response(text=page.render(store, LANG), content_type="text/html", charset="utf-8")


async def handle_logo(_request):
    return web.FileResponse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "logo.png"))


# ---------------------------------------------------------------- commands
@group.command(name="link", description="Link a WoW character (you get a code for /ns discord)")
async def cmd_link(inter: discord.Interaction):
    code = store.new_code(inter.user.id)
    await inter.response.send_message(T["link"].format(code=code), ephemeral=True)


@group.command(name="unlink", description="Remove all your linked characters and your rank role")
async def cmd_unlink(inter: discord.Interaction):
    chars = store.unlink(inter.user.id)
    if not chars:
        await inter.response.send_message(T["not_linked"], ephemeral=True)
        return
    await inter.response.defer(ephemeral=True)
    async with role_lock:
        await update_member(inter.guild, inter.user.id, announce=False)
    await inter.followup.send(T["unlinked"].format(chars=", ".join(map(display_name, chars))), ephemeral=True)


@group.command(name="rank", description="Show the judge rank of you or another member")
@app_commands.describe(member="Member (default: you)")
async def cmd_rank(inter: discord.Interaction, member: discord.Member = None):
    member = member or inter.user
    n, f, char = store.best_of(member.id)
    if not char:
        await inter.response.send_message(T["not_linked"], ephemeral=True)
        return
    await inter.response.send_message(rank_text(member.display_name, n, f),
                                      allowed_mentions=discord.AllowedMentions.none())


@group.command(name="top", description="The judges who rated the most names")
async def cmd_top(inter: discord.Interaction):
    rows = store.top(10)
    if not rows:
        await inter.response.send_message(T["top_empty"], ephemeral=True)
        return
    lines = []
    for i, (char, n, f) in enumerate(rows, 1):
        r = ranks.rank_of(n)
        owner = store.owner_of(char)
        who = f"**{display_name(char)}**" + (f" (<@{owner}>)" if owner else "")
        lines.append(f"`{i:>2}.` {ranks.tier(r)[1]} {who} – {ranks.rank_name(r, f, LANG)} · {n}")
    embed = discord.Embed(title=T["top_title"], description="\n".join(lines), colour=0xFFA62B)
    await inter.response.send_message(embed=embed, allowed_mentions=discord.AllowedMentions.none())


@group.command(name="name", description="Look up the NameScore of a player, guild or pet")
@app_commands.describe(name="Name as in the game – first name is enough")
async def cmd_name(inter: discord.Interaction, name: str):
    keys = store.find(name)
    if not keys:
        await inter.response.send_message(T["not_found"].format(q=name), ephemeral=True)
        return
    embeds = []
    for key in keys[:3]:
        sc = store.score(key)
        e = discord.Embed(title=key_name(key, bold=False))
        if store.is_hidden(key) or not sc:
            e.description = T["hidden"]
            e.colour = 0x777777
        elif sc[1] < MIN_VOTES:
            e.description = T["too_few"].format(n=sc[1], min=MIN_VOTES)
            e.colour = 0x777777
        else:
            label, colour = ranks.score_rank(sc[0], LANG)
            e.colour = colour
            e.description = f"**{sc[0]:.1f} {label}** · {T['votes'].format(n=sc[1])}"
            if sc[2]:
                e.description += "\n" + ", ".join(f"{ranks.tag_label(t, LANG)} ({c})" for t, c in sc[2][:4])
        embeds.append(e)
    await inter.response.send_message(embeds=embeds, allowed_mentions=discord.AllowedMentions.none())


@group.command(name="week", description="The NameScore week: new votes, name of the week, busiest judge")
async def cmd_week(inter: discord.Interaction):
    embed, _ = week_embed()
    await inter.response.send_message(embed=embed, allowed_mentions=discord.AllowedMentions.none())


@group.command(name="channel", description="Admin: post rank-ups in this channel")
@app_commands.default_permissions(manage_guild=True)
async def cmd_channel(inter: discord.Interaction):
    store.set("channel", inter.channel_id)
    await inter.response.send_message(T["channel_set"].format(channel=inter.channel.mention), ephemeral=True)


@group.command(name="set", description="Admin: correct the number of rated names of a character")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(character="Character as in the game, e.g. Tankenstein Eisenfaust", names="Rated names",
                       faction="H = Horde, A = Alliance")
async def cmd_set(inter: discord.Interaction, character: str, names: app_commands.Range[int, 0, 100000],
                  faction: str = "H"):
    await inter.response.defer(ephemeral=True)
    char = character.strip().replace(" ", "-")
    store.set_count(char, names, "A" if faction.upper().startswith("A") else "H")
    owner = store.owner_of(char)
    if owner:
        async with role_lock:
            await update_member(inter.guild, owner)
    await inter.followup.send(T["set_done"].format(char=display_name(char), n=names), ephemeral=True)


@group.command(name="refresh", description="Admin: re-check the rank roles of all linked members")
@app_commands.default_permissions(manage_guild=True)
async def cmd_refresh(inter: discord.Interaction):
    await inter.response.defer(ephemeral=True)
    async with role_lock:
        users = store.linked_users()
        for uid in users:
            await update_member(inter.guild, uid, announce=False)
    await inter.followup.send(T["refreshed"].format(n=len(users)), ephemeral=True)


tree.add_command(group)


# ---------------------------------------------------------------- start
@client.event
async def setup_hook():
    guild = discord.Object(id=GUILD_ID)
    tree.copy_global_to(guild=guild)
    await tree.sync(guild=guild)
    app = web.Application(client_max_size=MAX_UPLOAD)
    app.router.add_post("/upload", handle_upload)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/", handle_page)
    app.router.add_get("/logo.png", handle_logo)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    log.info("upload server on port %d", PORT)


@client.event
async def on_ready():
    log.info("logged in as %s", client.user)
    guild = client.get_guild(GUILD_ID)
    if guild:
        for old, new in ranks.legacy_roles(LANG).items():
            role = discord.utils.get(guild.roles, name=old)
            if role and not discord.utils.get(guild.roles, name=new):
                try:
                    await role.edit(name=new, reason="NameScore rank renamed")
                    log.info("renamed role %s -> %s", old, new)
                except discord.HTTPException as e:
                    log.warning("could not rename role %s: %s", old, e)
    if not weekly_recap.is_running():
        weekly_recap.start()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client.run(TOKEN, log_handler=None)
