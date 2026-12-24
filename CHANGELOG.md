# NameScore

## v1.2.3
- The addon now shows up in its own category in the AddOn list, together with the author's other addons.

## v1.2.2
- Score ranks use the same quality names as the game: in German *Verbreitet, Selten, Rar* (blue is
  *Rar*, not *Selten*), plus fixes in French and Spanish
- German judge ranks 6 and 7 of the Horde follow the old PvP ranks: *Steingardist der Spitznamen* and
  *Blutgardist der Wortspiele*
- On/off in chat messages is translated, and the command help lists the *cute* tag

## v1.2.1
- Clearer judge rank names: rank 8 is now *Zornbringer/Kürassier der Rufnamen* (English
  *…of Callsigns*), rank 12 *Kriegsherr/Marschall der Namensgebung* (*…of Naming*)

## v1.1.1
- **Judge ranks:** every name you rate makes you a better judge. 14 ranks at 1, 5, 10,
  20, 30, 40, 50, 75, 100, 150, 200, 250, 500 and 1000 rated names – modelled on the old
  PvP ranks of your faction, with a twist: from *Scout of Names* and *Private of
  Pseudonyms* up to *High Warlord of Names* and *Grand Marshal of Names*, with the PvP
  rank badges. Every name you ever rated counts once per character; deleted or old votes
  don't lower your rank. A rank-up gets a line in chat.
- **Judges list:** a new *Judges* tab in the hall of fame shows who in your guild, group
  and friends rated the most names. Only the number is shared. Don't want to be listed?
  Switch off *Show me in the judges list* in the settings.
- Judge ranks also appear in player tooltips (can be switched off), on the *Me* tab, in
  the minimap tooltip and with `/ns judges` (German `/ns richter`).

## v1.1.0
- **Sync with friends:** NameScore now also exchanges votes with the online friends on
  your friend list – even across guilds. They are asked invisibly by whisper at login,
  on `/ns sync` and when they come online; friends who use NameScore also get your new
  votes right away. Works with friends on 0.4 or newer. Nothing about friends is saved.
  Switch it off with `/ns friends` (German `/ns freunde`) or in the settings. The
  minimap tooltip shows how many online friends use NameScore.
- **Hall of fame fits its content:** the window is only as tall as the entries it shows
  and keeps its top edge when you switch tabs.
- **Update notice:** if someone in your guild or group runs a newer full release of
  NameScore, you get a one-time hint in chat and a line in the minimap button tooltip.
  Betas never trigger it.

## v1.0.0 – first stable release

**NameScore** lets you and your guild rate the names of players, guilds and hunter pets
with ½ to 5 stars and tags – and shows the community score right in the tooltip,
Raider.io style. Made for World of Warcraft: Forever.

- Score from 1 to 10 with a rank in item quality colors, from *Poor* to *Legendary*
- 8 tags: Funny, Epic, Creative, Wordplay, Lore, Classic, Cute, Cringe
- Rate via right-click on any player or pet, or with `/ns`
- Fair: a score only shows from 2 votes, and anyone can opt out with `/ns optout`
- Hall of fame, your own score (`/ns me`), guild user count, minimap button, key bindings
- No external servers: votes are synced invisibly through guild and group
- ElvUI and EllesmereUI support; English, German, French and Spanish

Changes since 0.6.0:
- Opt-out now **hides** the votes for a player instead of deleting them: after `/ns optin`
  all earlier scores are back
- `/ns optout` now only switches ratings off and `/ns optin` switches them back on
  (before, `/ns optout` toggled)

## v0.6.0
- **How many in your guild use NameScore:** `/ns users` (German `/ns nutzer`) and the
  minimap button tooltip show e.g. "5 of 23 online guild members use NameScore" –
  a number only, no names. Members on versions before 0.6 are counted separately as
  "older version" if they sent NameScore messages in the guild recently.

## v0.5.0
- **"Don't rate me" (opt-out):** `/ns optout` or *Options → AddOns → NameScore*.
  Everyone with NameScore 0.5 or newer stops showing and accepting ratings of your name
  and your pets, and deletes their votes for you (since 1.0 they are only hidden). The tooltip says "doesn't want to be
  rated". Your guild is not affected. You can switch it back on any time.
- **New tag:** Cute (8 tags in total)

## v0.4.0
- **Your own score:** `/ns me` (or the new *Me* tab in the hall of fame) shows what
  others think of your name, your guild and your pets – score, top tags and how many
  votes gave how many stars. Without the names of the voters.
- **New tags:** Wordplay, Lore and Classic (7 tags in total)
- **Key bindings** for "Rate target" and "Open/close hall of fame"
  (*Options → Key Bindings → AddOns → NameScore*)
- **Smarter sync:** only votes you don't have yet are sent. Each player remembers up to
  when it is complete per sender, so nothing missed while offline gets skipped, and
  large vote lists continue in batches of 300. Clients before 0.4 are still answered.
- **Badge size** setting: small (one text line), normal or large
  (*Options → AddOns → NameScore* or `/ns size small|normal|large`)
- **French and Spanish** translations

## v0.3.0
- **Guild names:** rate a player's guild via right-click (*Rate guild*) or `/ns guild`;
  the guild score appears next to the guild name in the tooltip. Your own guild can't be rated.
- **Hunter pets:** rate other players' pets (and warlock demons); the score shows in the
  pet's tooltip. Pets are stored together with their owner, so two "Wolfi"s don't share a score.
- **Score from 2 votes:** rank and score only appear once a name has at least 2 votes
  (adjustable); before that the tooltip shows "too few votes (1/2)"
- **Your own vote** is shown in the tooltip ("you: 3.5")
- **Delete your vote** with the *Delete* button in the rating window or `/ns delete`;
  the deletion is synced to the others
- **Hall of fame** (`/ns top`): best and worst rated names and your own votes; click a
  name to change your vote
- **Settings** in *Options → AddOns → NameScore* (`/ns options`): tooltip on/off, own vote
  on/off, votes needed for a score, ElvUI / EllesmereUI style
- Votes older than 6 months are removed automatically to keep sync fast
- **EllesmereUI support:** the rating window and hall of fame follow your EllesmereUI
  theme, accent color and font via its official skinning API
- Hall of fame: names with the same score are sorted by votes, then alphabetically
- **Minimap button:** left-click opens the hall of fame, right-click the settings;
  also in the addon compartment, collected by EllesmereUI's minimap button bar;
  hide it with `/ns minimap` or in the settings
- Own star graphic in the rating window and tooltip (the raid target star looks
  different in WoW: Forever), more compact rating window

## v0.2.0
- Rating window with ½ to 5 stars (half stars allowed) and multiple tags (Funny, Epic, Creative, Cringe)
- "Rate name" entry in the right-click menu of players (target, party, raid,
  focus, chat names, guild roster)
- Compact tooltip badge (two lines) with score, rank (Poor to Legendary), score bar and top tags
- Automatic ElvUI skin when ElvUI is installed
- Your own vote is preselected when reopening the rating window
- English and German localization
- Sync only via guild and party/raid (WoW: Forever does not allow addon messages in chat channels)
- Fixed own guild echo being counted as a second vote (WoW: Forever surnames
  arrive as "First Last" or "First-Last" depending on the source)
- Player names are shown with their surname
- `/ns check` also finds players by first name only
- Fixed Lua errors on mouseover in dungeons; tooltip errors are now caught
  and reported once instead of spamming
- Fixed Backdrop.lua error spam in dungeons: the tooltip badge border no
  longer uses BackdropTemplate
