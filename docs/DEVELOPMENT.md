# NameScore – development notes

Everything that is only relevant for working on NameScore. The player-facing
description is the [README](../README.md).

## Releasing

One click: go to **Actions → Release → Run workflow**, enter a version like `0.4.0` or
`0.4.0-beta1` and start it. The workflow creates the tag itself. Versions with `beta`
or `alpha` are uploaded as test versions.

Alternatively push a tag yourself:

```bash
git tag v0.4.0
git push origin v0.4.0
```

The GitHub Action builds the zip with the [BigWigs Packager](https://github.com/BigWigsMods/packager)
and attaches it to a GitHub release. The minimap libraries (LibStub, CallbackHandler-1.0,
LibDataBroker-1.1, LibDBIcon-1.0) are committed in `Libs/`, so the build downloads and
installs nothing; to update them, replace the files (sources are noted in `.pkgmeta`). It also uploads to the stores that are set up:

| Store | In `NameScore.toc` | GitHub secret |
|---|---|---|
| CurseForge | `## X-Curse-Project-ID: 1788050` | `CF_API_KEY` ([API tokens](https://authors.curseforge.com/account/api-tokens)) |
| Wago Addons | `## X-Wago-ID: QKyqVaK7` | `WAGO_API_TOKEN` (Wago developer dashboard) |

Secrets go into the GitHub repo under *Settings → Secrets and variables → Actions*.

The CurseForge project description is in [`curseforge.md`](curseforge.md), the banner
images in [`images/`](images/) with their source in [`banner-source/`](banner-source/),
the project logo (400×400) in [`../media/icon-400.png`](../media/icon-400.png).

## Sync protocol

All messages use the addon prefix `NAMESCORE`. Each player only sends their **own**
votes; the game sets the sender of every addon message, so votes can't be faked on
behalf of others.

| Message | Meaning |
|---|---|
| `V\|<key>\|<score>\|<tags>\|<time>` | A vote: score 1–10 (half stars), `0` = vote deleted |
| `SYN` (guild/group, or whispered to online friends) | "Who has votes for me?" |
| `HI\|<time>` (whisper) | "My newest own vote is from `<time>`" |
| `GET\|<since>` (whisper) | Sent only if that is newer than what we have from them |
| `END\|<time>\|<more>` (whisper) | All own votes since `<since>` were sent (oldest first, max 300); `more` = 1 if another batch follows |
| `REQ` | Request from clients before 0.4; answered with up to 300 own votes |
| `PING` (guild) / `PONG\|<version>` (whisper) | Counting NameScore users in the guild; only the number is shown, names are kept in memory for the few seconds of a count |
| `VER\|<version>` (guild/group, at login) | Own version; a newer full release (no beta) triggers a one-time update notice. Older clients ignore it |
| `J\|<count>\|<H/A>` (guild/group/friend peers, at login, ~30 s after new ratings, whispered on `SYN`) | How many names the sender rated, and their faction for the rank names. `J\|-1\|…` = "don't list me" (since 1.2) |
| `DC\|<code>` (guild/group/friend peers, on `/ns discord`, at login for 14 days, whispered on `SYN`) | Link code from the NameScore Discord bot (4–12 letters/digits). Receivers keep it 30 days in `NameScoreDB.links`; the bot reads it from the uploader's SavedVariables (since 1.2) |
| `OPT\|<0/1>\|<time>` (guild/group, and whispered on `SYN`) | Sender opts out of (1) or back into (0) being rated; newest choice wins. Covers the sender and their pets, not their guild |

**Friends sync (1.1):** at login, on `/ns sync` and when a friend comes online, `SYN`
is whispered to every online friend who is not in our guild or group (at most once per
10 minutes per friend). It needs nothing new on the other side: every client since 0.4
answers `SYN` on any channel. Friends who answer (`HI`, or a whispered `SYN` from them)
become *peers* for the session and also get live `V` and `OPT` messages by whisper.
Peers are memory only; going offline removes them. The game's "player not found" line
for one of these whispers is filtered out of the chat.

Per sender NameScore remembers up to when it is complete (`NameScoreDB.sync`). Live
votes don't move that mark, so votes missed while offline are never skipped.

WoW: Forever does not allow addon messages in custom chat channels, so sync only uses
guild, party/raid and whispers.

## Saved data

`NameScoreDB.votes[key][voter] = { s = 0..10, tags = { [tag] = true }, ts = time }`

| Kind | Key |
|---|---|
| Player | `First-Last` (WoW: Forever surnames, spaces become `-`) |
| Guild | `G:<guild name>` |
| Pet | `P:<owner key>:<pet name>` |

`NameScoreDB.optout[player] = { on = bool, ts = time }` – opt-out choices of others. Votes for an opted-out player and their pets are kept but hidden everywhere, so an opt-in restores them.

`NameScoreDB.rated[character][key] = true` – every name this character ever rated (judge rank); never pruned.
`NameScoreDB.judges[player] = { n = count, f = "H"/"A", ts = time }` – judge counts of others; dropped after 6 months without news.

`NameScoreDB.links[player] = { c = code, ts = time }` – Discord link codes; `NameScoreDB.chars[character] = { f = "H"/"A" }` – own characters' factions. Both are for the [Discord bot](../discord-bot/README.md).

Tag ids are `lustig episch kreativ wortspiel lore klassiker cute cringe`; older versions
ignore ids they don't know. Votes older than 6 months are removed on login.

## Testing in the game

- New files (textures, Lua files, `Bindings.xml`, libraries) are only picked up after
  restarting WoW; `/reload` is not enough.
- Errors: install BugSack + BugGrabber. Inside dungeons many unit values are *secret
  values*; never do string operations, comparisons or math on them.
