"""Runs the upload handler and role logic against fake Discord objects."""
import asyncio
import json
import os
import sys
import tempfile

tmp = tempfile.mkdtemp()
os.environ.update(DISCORD_TOKEN="x", GUILD_ID="1", UPLOAD_TOKEN="secret", DATA_DIR=tmp, ANNOUNCE_CHANNEL_ID="9")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import discord  # noqa: E402
import bot  # noqa: E402

SAMPLE = open(os.path.join(os.path.dirname(__file__), "sample_NameScore.lua"), encoding="utf-8").read()
fails = 0


def check(name, ok, info=""):
    global fails
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"  -> {info}"))
    fails += 0 if ok else 1


class Role:
    def __init__(self, name, colour, hoist):
        self.name, self.colour, self.hoist = name, colour, hoist


class Member:
    def __init__(self, uid):
        self.id, self.roles, self.mention, self.display_name = uid, [], f"<@{uid}>", f"user{uid}"

    async def add_roles(self, *roles, reason=None):
        self.roles += [r for r in roles if r not in self.roles]

    async def remove_roles(self, *roles, reason=None):
        self.roles = [r for r in self.roles if r not in roles]


class Channel:
    def __init__(self):
        self.msgs = []

    async def send(self, text, **kw):
        self.msgs.append(text)


class Guild:
    def __init__(self):
        self.roles, self.members, self.channel = [], {111: Member(111)}, Channel()

    async def create_role(self, name, colour, hoist, mentionable, reason):
        r = Role(name, colour, hoist)
        self.roles.append(r)
        return r

    def get_member(self, uid):
        return self.members.get(uid)

    async def fetch_member(self, uid):
        raise discord.NotFound.__new__(discord.NotFound)

    def get_channel(self, cid):
        return self.channel if cid == 9 else None


class User:
    def __init__(self):
        self.dms = []

    async def send(self, text):
        self.dms.append(text)


guild, user = Guild(), User()
bot.client.get_guild = lambda gid: guild


async def fetch_user(uid):
    return user
bot.client.fetch_user = fetch_user


class Req:
    def __init__(self, body, token="secret"):
        self.headers = {"Authorization": f"Bearer {token}"}
        self.body = body.encode("utf-8")

    async def read(self):
        return self.body


async def upload(text, token="secret"):
    resp = await bot.handle_upload(Req(text, token))
    return resp.status, json.loads(resp.body)


async def main():
    status, _ = await upload(SAMPLE, token="wrong")
    check("wrong token rejected", status == 401)
    status, _ = await upload("garbage = {")
    check("broken file rejected", status == 400, status)

    code = bot.store.new_code(111)
    status, res = await upload(SAMPLE.replace("PLACEHOLDER", code))
    check("upload ok", status == 200 and res["linked"] == 1, res)
    m = guild.members[111]
    check("role given (52 -> rank 7)", [r.name for r in m.roles] == ["🗡️ Blutgardist der Wortspiele"], [r.name for r in m.roles])
    check("DM sent", user.dms and "Fleißig Biene" in user.dms[0], user.dms)
    check("welcome post", guild.channel.msgs and "Fleißig Biene" in guild.channel.msgs[-1], guild.channel.msgs)
    check("no hoist below rank 10", not m.roles[0].hoist)

    n_msgs = len(guild.channel.msgs)
    status, res = await upload(SAMPLE.replace('["n"] = 52', '["n"] = 160'))
    check("rank-up swaps role", [r.name for r in m.roles] == ["🛡️ Feldherr der Namen"], [r.name for r in m.roles])
    check("rank-up announced", len(guild.channel.msgs) == n_msgs + 1 and "Feldherr der Namen" in guild.channel.msgs[-1],
          guild.channel.msgs)
    check("hoisted from rank 10", m.roles[0].hoist)

    n_msgs = len(guild.channel.msgs)
    await upload(SAMPLE.replace('["n"] = 52', '["n"] = 160'))
    check("same data -> no post", len(guild.channel.msgs) == n_msgs)

    bot.store.unlink(111)
    await bot.update_member(guild, 111, announce=False)
    check("unlink removes role", m.roles == [])
    check("unlink resets announce state", bot.store.shown_rank(111) is None)
    changed = await bot.update_member(guild, 222)
    check("unknown member ignored", changed is False)


asyncio.run(main())
print("failed:", fails)
sys.exit(1 if fails else 0)
