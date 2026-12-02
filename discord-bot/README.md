# NameScore Discord bot

Gives members of a Discord server a role for their NameScore **judge rank**
(how many names they rated in the game) and posts rank-ups.

WoW addons can't reach the internet. So **one player** runs a small uploader that
sends their `NameScore.lua` SavedVariables to the bot after every logout or `/reload`.
Thanks to the addon's sync, that file already holds the judge counts of everyone in
their guild, group and friend list.

```
WoW (/ns discord CODE) --sync--> keeper's WoW --SavedVariables--> uploader (Windows)
      --HTTP--> bot (Docker) --> Discord roles + rank-up posts
```

## 1. Create the Discord app

1. <https://discord.com/developers/applications> → *New Application* (e.g. "NameScore").
2. *Bot* → *Reset Token* → copy it (that's `DISCORD_TOKEN`). No privileged intents needed.
3. *OAuth2 → URL Generator*: scopes `bot` + `applications.commands`, bot permissions
   **Manage Roles**, **Send Messages**, **Embed Links**. Open the URL and add the bot to your server.
4. In Discord: *Server Settings → Roles* – drag the bot's role **above** where the rank
   roles should go (a bot can only manage roles below its own).
5. Server ID: enable *Developer Mode* (User Settings → Advanced), right-click the server →
   *Copy Server ID* (that's `GUILD_ID`).

## 2. Run the bot (Docker, e.g. Unraid)

Image: `ghcr.io/drakner-chio/namescore-discord:latest` (built by GitHub Actions on every
change in `discord-bot/`; make the package public once under GitHub → Packages →
*namescore-discord* → *Package settings*, or log in to ghcr.io on the server).

| Setting | Value |
|---|---|
| Port | `8787` (the uploader sends to it; only needs to be reachable in your LAN) |
| Volume | `/data` → e.g. `/mnt/user/appdata/namescore-discord` |
| `DISCORD_TOKEN` | bot token |
| `GUILD_ID` | server ID |
| `UPLOAD_TOKEN` | any long random secret, also goes into the uploader's `config.json` |
| `LANG_RANKS` | `de` (default) or `en` – language of the rank names |
| `HOIST_FROM` | `10` – from this rank on, members are shown separately in the member list |
| `ANNOUNCE_CHANNEL_ID` | optional; or use `/namescore channel` in the channel |

On Unraid: open the terminal (`>_` icon at the top right).

**Step A – once.** Replace the two placeholders first, then paste everything:

```bash
mkdir -p /mnt/user/appdata/namescore-discord
cat > /mnt/user/appdata/namescore-discord/bot.env <<EOF
DISCORD_TOKEN=PASTE_BOT_TOKEN_HERE
GUILD_ID=PASTE_SERVER_ID_HERE
UPLOAD_TOKEN=$(openssl rand -hex 24)
LANG_RANKS=de
EOF
cat /mnt/user/appdata/namescore-discord/bot.env
```

The last line shows the file; the `UPLOAD_TOKEN` goes into the uploader's `config.json`.
To change something later: `nano /mnt/user/appdata/namescore-discord/bot.env`, then step B.

**Step B – start, and the same for every update.** Copy as is:

```bash
docker pull ghcr.io/drakner-chio/namescore-discord:latest
docker rm -f namescore-discord 2>/dev/null
docker run -d --name namescore-discord --restart unless-stopped -p 8787:8787 \
  -v /mnt/user/appdata/namescore-discord:/data \
  --env-file /mnt/user/appdata/namescore-discord/bot.env \
  ghcr.io/drakner-chio/namescore-discord:latest
docker logs -f namescore-discord
```

The log should end with `logged in as NameScore#…`; leave it with Ctrl+C (the bot keeps
running). The container then also shows up in Unraid's *Docker* tab.

## 3. Uploader (Windows, on the keeper's PC)

Copy the `uploader` folder somewhere (e.g. `C:\NameScoreUploader`).

1. Copy `config.example.json` to `config.json` and fill in `server` (e.g.
   `http://192.168.178.10:8787`) and `token` (= `UPLOAD_TOKEN`). If WoW is not in
   `C:\Program Files (x86)\World of Warcraft`, set `wowFolder`, or put the full path(s)
   of `…\WTF\Account\<ACCOUNT>\SavedVariables\NameScore.lua` into `savedVariables`.
2. Double-click **Test.cmd** – it uploads once and shows the result.
3. Double-click **Install.cmd** – the uploader now runs invisibly and starts with Windows.
   Log: `uploader.log` next to the script. **Uninstall.cmd** removes it again.

It only uses Windows PowerShell, nothing to install. It reads the file; the game and the
addon are not touched.

## Commands

| Command | Who | What |
|---|---|---|
| `/namescore link` | everyone | Get a code, then type `/ns discord CODE` in the game |
| `/namescore unlink` | everyone | Remove your linked characters and your role |
| `/namescore rank [member]` | everyone | Judge rank, count, next rank |
| `/namescore top` | everyone | Top 10 judges |
| `/namescore channel` | admins | Post rank-ups in this channel |
| `/namescore set <character> <names>` | admins | Correct a count |
| `/namescore refresh` | admins | Re-check all rank roles |

## Good to know

- A member gets the rank of their best linked character. Roles are created when first
  needed (emoji + rank name, item quality colours); no server boost needed.
- Ranks update when the keeper logs out or reloads, for players their game has seen
  through guild, group or friend list. Counts never go down.
- Counts come from the players' own addons and are trusted, like in the addon.
- Tests: `python tests/test_store.py` and (with discord.py installed) `python tests/test_bot.py`.
