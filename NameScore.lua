-- NameScore: rate player, guild and pet names, community score in the tooltip
-- Core: keys, data storage, score calculation, in-game sync, slash commands
local ADDON_NAME, ns = ...
local L = ns.L

local PREFIX = "NAMESCORE"
local OLD_SYNC_CHANNEL = "NameScoreSync"
local MAX_SYNC_VOTES = 300      -- max. own votes sent per sync reply
local SEND_INTERVAL = 0.25      -- seconds between addon messages (throttling)
local MAX_AGE = 180 * 86400     -- votes older than ~6 months are removed

ns.DEFAULTS = {
    showBadge = true,   -- tooltip badge on/off
    showOwn   = true,   -- show your own vote in the tooltip
    minVotes  = 2,      -- votes needed before a score is shown
    elvSkin   = true,   -- use ElvUI / EllesmereUI style if installed
    showMinimap = true, -- minimap button
    badgeSize = 2,      -- tooltip badge: 1 small (one line), 2 normal, 3 large
    optOut    = false,  -- "don't rate me": others stop showing and accepting ratings of us
    friendsSync = true, -- also sync with online friends from the friend list (whispers)
    showInJudges = true, -- share how many names we rated (judges list of others)
    showJudgeTT = true,  -- show the judge rank of players in their tooltip
}

-- Internal tag ids. They are part of the sync protocol and saved data,
-- so they stay as they are; display names come from the locale.
-- Older versions simply ignore tag ids they don't know.
ns.TAGS = { "lustig", "episch", "kreativ", "wortspiel", "lore", "klassiker", "cute", "cringe" }
local VALID_TAG = {}
for _, t in ipairs(ns.TAGS) do VALID_TAG[t] = true end

-- Words accepted for tags in slash commands (English, German, French, Spanish)
local TAG_ALIAS = {
    funny = "lustig", lustig = "lustig", ["drôle"] = "lustig", drole = "lustig", gracioso = "lustig",
    epic = "episch", episch = "episch", ["épique"] = "episch", epique = "episch", ["épico"] = "episch", epico = "episch",
    creative = "kreativ", kreativ = "kreativ", ["créatif"] = "kreativ", creatif = "kreativ", creativo = "kreativ",
    wordplay = "wortspiel", pun = "wortspiel", wortspiel = "wortspiel", calembour = "wortspiel", ingenioso = "wortspiel",
    lore = "lore",
    classic = "klassiker", klassiker = "klassiker", classique = "klassiker", ["clásico"] = "klassiker", clasico = "klassiker",
    cute = "cute", ["süß"] = "cute", suess = "cute", suss = "cute", mignon = "cute", adorable = "cute", lindo = "cute",
    cringe = "cringe", ["gênant"] = "cringe", genant = "cringe", vergonzoso = "cringe",
}

function ns.TagLabel(tag)
    return L["TAG_" .. tag] or tag
end

-- Rank scale styled after item quality colors
ns.RANKS = {
    { min = 9.5, label = L.RANK_LEGENDARY, hex = "ff8000" },
    { min = 8.5, label = L.RANK_EPIC,      hex = "a335ee" },
    { min = 7.0, label = L.RANK_RARE,      hex = "0070dd" },
    { min = 5.0, label = L.RANK_UNCOMMON,  hex = "1eff00" },
    { min = 3.0, label = L.RANK_COMMON,    hex = "ffffff" },
    { min = 0,   label = L.RANK_POOR,      hex = "9d9d9d" },
}

local lastReq = {}

-- ---------------------------------------------------------------
-- Helpers
-- ---------------------------------------------------------------
function ns.Print(msg)
    DEFAULT_CHAT_FRAME:AddMessage("|cffff8000NameScore|r: " .. msg)
end

-- In instances the game can hide unit data behind "secret values". They must
-- not be used in string operations or comparisons, so everything checks first.
function ns.IsSecret(v)
    return issecretvalue ~= nil and issecretvalue(v) == true
end
local IsSecret = ns.IsSecret

function ns.Setting(name)
    local s = ns.db and ns.db.settings
    if s and s[name] ~= nil then return s[name] end
    return ns.DEFAULTS[name]
end

local function Trim(s)
    return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

-- ---------------------------------------------------------------
-- Keys
--   Player: "First-Last"
--   Guild:  "G:<guild name>"
--   Pet:    "P:<owner key>:<pet name>"  (pet names are not unique, the owner is)
-- ---------------------------------------------------------------

-- Canonical key for player names. WoW: Forever has surnames and reports them
-- in different shapes: UnitName("player") gives "First Last", targets give
-- ("First", "Last") and addon message senders arrive as "First-Last".
-- All of them become "First-Last", so the same player always has one key.
function ns.FullName(name, realm)
    if not name or name == "" then return nil end
    local full = name
    if realm and realm ~= "" then full = name .. "-" .. realm end
    full = Trim(full):gsub("%s+", "-")
    if full == "" then return nil end
    return full
end

function ns.GuildKey(guildName)
    if type(guildName) ~= "string" then return nil end
    guildName = Trim(guildName)
    if guildName == "" then return nil end
    return "G:" .. guildName
end

function ns.PetKey(ownerKey, petName)
    if not ownerKey or type(petName) ~= "string" then return nil end
    petName = Trim(petName)
    if petName == "" or petName:find("[:|]") then return nil end
    return "P:" .. ownerKey .. ":" .. petName
end

-- Returns "player", "guild" or "pet" plus the parts of the key
function ns.ParseKey(key)
    local guild = key:match("^G:(.+)$")
    if guild then return "guild", guild end
    local owner, pet = key:match("^P:([^:]+):(.+)$")
    if owner then return "pet", pet, owner end
    return "player", key
end

-- Readable name for chat and windows
local function PlayerDisplay(key)
    return (key:gsub("-", " "))
end

function ns.ShortName(key)
    local kind, a, b = ns.ParseKey(key)
    if kind == "guild" then return "<" .. a .. ">" end
    if kind == "pet" then return string.format(L.PET_DISPLAY, a, PlayerDisplay(b)) end
    return PlayerDisplay(a)
end

function ns.MyGuildKey()
    if not IsInGuild() then return nil end
    local g = GetGuildInfo("player")
    if IsSecret(g) then return nil end
    return ns.GuildKey(g)
end

-- ---------------------------------------------------------------
-- Opt-out ("don't rate me"). A player can only opt out themselves: the flag is
-- taken from the sender of an addon message, which the game sets. It covers the
-- player and their pets, not their guild (a guild belongs to many people).
-- Votes for an opted-out player are kept but hidden everywhere, so an opt-in
-- brings them back unchanged.
-- ---------------------------------------------------------------

-- The player a key belongs to (players and pets), nil for guilds
local function OwnerOf(key)
    local kind, a, owner = ns.ParseKey(key)
    if kind == "player" then return a end
    if kind == "pet" then return owner end
    return nil
end

function ns.IsOptedOut(key)
    local owner = key and OwnerOf(key)
    if not owner or not ns.db then return false end
    if ns.me and owner:lower() == ns.me:lower() then return ns.Setting("optOut") == true end
    local o = ns.db.optout[owner]
    return o ~= nil and o.on == true
end

-- Returns the reason why this key may not be rated by us, or nil
function ns.OwnReason(key)
    if not ns.me or not key then return L.NO_TARGET end
    if key:lower() == ns.me:lower() then return L.NO_SELF end
    local kind, _, owner = ns.ParseKey(key)
    if kind == "guild" and key == ns.MyGuildKey() then return L.NO_SELF_GUILD end
    if kind == "pet" and owner:lower() == ns.me:lower() then return L.NO_SELF_PET end
    if ns.IsOptedOut(key) then return string.format(L.OPTED_OUT_RATE, ns.ShortName(OwnerOf(key))) end
    return nil
end

-- Finds the stored key for a typed name: exact match first,
-- otherwise a unique player whose key starts with "Name-"
function ns.FindKey(typed)
    local key = ns.FullName(typed)
    if not key or ns.db.votes[key] then return key end
    local prefix, found = key:lower() .. "-", nil
    for k in pairs(ns.db.votes) do
        if k:lower():sub(1, #prefix) == prefix then
            if found then return key end   -- ambiguous, keep the typed name
            found = k
        end
    end
    return found or key
end

-- ---------------------------------------------------------------
-- Reading units: players, their guild, and pets
-- ---------------------------------------------------------------

-- "%s's Pet" -> "^(.+)'s Pet$"; built from the game's own localized strings
local OWNER_PATTERNS = {}
for _, fmt in ipairs({ UNITNAME_TITLE_PET, UNITNAME_TITLE_MINION }) do
    if type(fmt) == "string" and fmt:find("%%s") then
        local p = fmt:gsub("([%^%$%(%)%%%.%[%]%*%+%-%?])", "%%%1"):gsub("%%%%s", "(.+)")
        OWNER_PATTERNS[#OWNER_PATTERNS + 1] = "^" .. p .. "$"
    end
end

-- Finds the owner in tooltip lines like "Pet of Drakner Beansen"
function ns.OwnerFromLines(lines)
    for i = 2, math.min(#lines, 4) do
        local text = lines[i]
        if type(text) == "string" and not IsSecret(text) then
            for _, p in ipairs(OWNER_PATTERNS) do
                local owner = text:match(p)
                if owner then return ns.FullName(owner) end
            end
        end
    end
    return nil
end

-- Left texts of a unit's tooltip, without showing anything on screen
local scanTip
function ns.UnitLines(unit)
    local lines = {}
    if C_TooltipInfo and C_TooltipInfo.GetUnit then
        local ok, data = pcall(C_TooltipInfo.GetUnit, unit)
        if ok and type(data) == "table" and data.lines then
            for i, line in ipairs(data.lines) do lines[i] = line.leftText end
            return lines
        end
    end
    if not scanTip then
        scanTip = CreateFrame("GameTooltip", "NameScoreScanTooltip", nil, "GameTooltipTemplate")
    end
    scanTip:SetOwner(WorldFrame, "ANCHOR_NONE")
    scanTip:SetUnit(unit)
    for i = 1, scanTip:NumLines() do
        local fs = _G["NameScoreScanTooltipTextLeft" .. i]
        lines[i] = fs and fs:GetText()
    end
    scanTip:Hide()
    return lines
end

-- Key for a unit (player or pet). `lines` are the unit's tooltip texts if
-- the caller already has them. Returns nil for NPCs and hidden data.
function ns.UnitKey(unit, lines)
    if not unit or IsSecret(unit) or not UnitExists(unit) then return nil end
    local name, realm = UnitName(unit)
    if IsSecret(name) or IsSecret(realm) or type(name) ~= "string" then return nil end
    if UnitIsPlayer(unit) then return ns.FullName(name, realm) end
    if not UnitPlayerControlled(unit) then return nil end   -- NPC
    -- A pet: find its owner
    local owner
    if UnitIsUnit(unit, "pet") then
        owner = ns.me
    else
        local ok, found = pcall(ns.OwnerFromLines, lines or ns.UnitLines(unit))
        owner = ok and found or nil
    end
    return ns.PetKey(owner, name)
end

function ns.UnitGuildKey(unit)
    if not unit or IsSecret(unit) or not UnitIsPlayer(unit) then return nil end
    local g = GetGuildInfo(unit)
    if IsSecret(g) then return nil end
    return ns.GuildKey(g)
end

function ns.TargetKey()
    local ok, key = pcall(ns.UnitKey, "target")
    return ok and key or nil
end

-- ---------------------------------------------------------------
-- Scores
-- ---------------------------------------------------------------
function ns.Rank(avg)
    for _, r in ipairs(ns.RANKS) do
        if avg >= r.min then return r end
    end
    return ns.RANKS[#ns.RANKS]
end

function ns.HexToRGB(hex)
    return tonumber(hex:sub(1, 2), 16) / 255, tonumber(hex:sub(3, 4), 16) / 255, tonumber(hex:sub(5, 6), 16) / 255
end

function ns.Plural(n, one, many)
    return n == 1 and one or many
end

function ns.SerializeTags(set)
    local list = {}
    for _, t in ipairs(ns.TAGS) do
        if set and set[t] then list[#list + 1] = t end
    end
    return table.concat(list, ",")
end

function ns.ParseTags(str)
    local set = {}
    for t in (str or ""):gmatch("[^,]+") do
        if VALID_TAG[t] then set[t] = true end
    end
    return set
end

-- Returns average (1-10), number of votes and tags sorted by frequency.
-- Deleted votes (s = 0) are kept so the deletion can be synced, but don't count.
function ns.GetScore(key)
    local votes = ns.db and ns.db.votes[key]
    if not votes or ns.IsOptedOut(key) then return nil end
    local sum, n, counts = 0, 0, {}
    for _, v in pairs(votes) do
        if v.s > 0 then
            sum = sum + v.s
            n = n + 1
            for t in pairs(v.tags or {}) do counts[t] = (counts[t] or 0) + 1 end
        end
    end
    if n == 0 then return nil end
    local tags = {}
    for _, t in ipairs(ns.TAGS) do
        if counts[t] then tags[#tags + 1] = { tag = t, count = counts[t] } end
    end
    table.sort(tags, function(a, b) return a.count > b.count end)
    return sum / n, n, tags
end

function ns.SizeLabel(size)
    return ({ L.SIZE_SMALL, L.SIZE_NORMAL, L.SIZE_LARGE })[size] or L.SIZE_NORMAL
end

function ns.MinVotes()
    return ns.Setting("minVotes")
end

-- One-line summary, e.g. "7.0 Rare (3 votes)" or "too few votes (1/2)"
function ns.ScoreLine(key)
    local avg, n = ns.GetScore(key)
    if not avg then return L.NOT_RATED end
    if n < ns.MinVotes() then
        return "|cffaaaaaa" .. string.format(L.TOO_FEW, n, ns.MinVotes()) .. "|r"
    end
    local r = ns.Rank(avg)
    return string.format("|cff%s%.1f %s|r |cffaaaaaa(%d %s)|r",
        r.hex, avg, r.label, n, ns.Plural(n, L.VOTE, L.VOTES))
end

-- Own vote, or nil if none (or deleted)
function ns.MyVote(key)
    local votes = ns.db.votes[key]
    local v = votes and votes[ns.me]
    if v and v.s > 0 then return v end
    return nil
end

-- Number of known votes in total (not counting deleted ones)
function ns.CountVotes()
    local total = 0
    for _, votes in pairs(ns.db.votes) do
        for _, v in pairs(votes) do
            if v.s > 0 then total = total + 1 end
        end
    end
    return total
end

-- ---------------------------------------------------------------
-- Your own scores: what others think of your name, guild and pets.
-- Deliberately without the names of the voters.
-- ---------------------------------------------------------------
local STAR_INLINE = "|TInterface\\AddOns\\NameScore\\media\\Star:0|t"

-- How many votes gave 5, 4, 3, 2, 1 stars (half stars rounded up)
function ns.GetDistribution(key)
    local dist = { 0, 0, 0, 0, 0 }
    for _, v in pairs((ns.db.votes[key]) or {}) do
        if v.s > 0 then
            local stars = math.ceil(v.s / 2)
            dist[stars] = dist[stars] + 1
        end
    end
    return dist
end

-- Lines { left, right } describing your own scores, for chat and the hall of fame
function ns.MyStatsLines()
    local lines = {}
    local function add(left, right) lines[#lines + 1] = { left, right or "" } end

    local function describe(key, label)
        local avg, n, tags = ns.GetScore(key)
        add(label, ns.ScoreLine(key))
        if not avg or n < ns.MinVotes() then return end
        local parts = {}
        for i = 1, math.min(#tags, 3) do
            parts[#parts + 1] = ns.TagLabel(tags[i].tag) .. " ×" .. tags[i].count
        end
        if #parts > 0 then add("   |cffffd100" .. table.concat(parts, " · ") .. "|r") end
        local dist, d = ns.GetDistribution(key), {}
        for stars = 5, 1, -1 do
            if dist[stars] > 0 then d[#d + 1] = stars .. STAR_INLINE .. " " .. dist[stars] end
        end
        add("   |cffaaaaaa" .. table.concat(d, "   ") .. "|r")
    end

    if ns.Setting("optOut") then
        add("|cffffffff" .. ns.ShortName(ns.me) .. "|r", "|cffaaaaaa" .. L.ME_OPTED_OUT .. "|r")
    else
        describe(ns.me, "|cffffffff" .. ns.ShortName(ns.me) .. "|r")
    end
    local gkey = ns.MyGuildKey()
    if gkey then describe(gkey, "|cff40c040" .. L.GUILD_LABEL .. " " .. ns.ShortName(gkey) .. "|r") end
    local prefix = "P:" .. ns.me .. ":"
    for key in pairs(ns.db.votes) do
        if key:sub(1, #prefix) == prefix and not ns.Setting("optOut") then
            describe(key, "|cffc8a070" .. string.format(L.ME_PET, key:sub(#prefix + 1)) .. "|r")
        end
    end
    return lines
end

function ns.PrintMyStats()
    ns.Print(L.ME_TITLE)
    for _, line in ipairs(ns.MyStatsLines()) do
        DEFAULT_CHAT_FRAME:AddMessage("   " .. line[1] .. (line[2] ~= "" and (": " .. line[2]) or ""))
    end
    DEFAULT_CHAT_FRAME:AddMessage("   |cff888888" .. L.ME_FOOTER .. "|r")
end

-- Key bindings (Bindings.xml)
function NameScore_RateTarget() ns.OpenRating(ns.TargetKey()) end
function NameScore_ToggleHall() ns.ToggleHall() end

-- ---------------------------------------------------------------
-- Sending with throttling (Blizzard rate-limits addon messages)
-- ---------------------------------------------------------------
local queue = {}

local function Enqueue(msg, chatType, target)
    queue[#queue + 1] = { msg, chatType, target }
end

C_Timer.NewTicker(SEND_INTERVAL, function()
    local m = table.remove(queue, 1)
    if m then C_ChatInfo.SendAddonMessage(PREFIX, m[1], m[2], m[3]) end
end)

-- Note: WoW Forever does not allow addon messages in custom chat channels,
-- so sync only uses guild and party/raid.
local function Broadcast(msg)
    if IsInGuild() then Enqueue(msg, "GUILD") end
    if IsInRaid() then Enqueue(msg, "RAID")
    elseif IsInGroup() then Enqueue(msg, "PARTY") end
end
ns.Broadcast = Broadcast

-- ---------------------------------------------------------------
-- Friends sync (since 1.1): online friends from the friend list are asked
-- with a whispered SYN; it works with every version since 0.4, because SYN
-- is answered on any channel. Friends who answer are remembered for this
-- session ("peers") and also get our live votes and opt-out by whisper.
-- Nothing about friends is saved.
-- ---------------------------------------------------------------
local friendPeers = {}          -- name -> true: friend uses NameScore (this session)
local friendAsked = {}          -- name -> GetTime() of our last whispered SYN
local friendOnline              -- name -> true, last known online friends (nil before login)
local FRIEND_ASK_AGAIN = 600    -- seconds before the same friend is asked again

local function FriendsEnabled()
    return ns.db and ns.Setting("friendsSync")
end

-- Online friends as canonical names
local function OnlineFriends()
    local list = {}
    local ok = pcall(function()
        local api = C_FriendList
        local num = (api and api.GetNumFriends and api.GetNumFriends()) or (GetNumFriends and GetNumFriends()) or 0
        for i = 1, num do
            local name, connected
            if api and api.GetFriendInfoByIndex then
                local info = api.GetFriendInfoByIndex(i)
                if info then name, connected = info.name, info.connected end
            elseif GetFriendInfo then
                local _
                name, _, _, _, connected = GetFriendInfo(i)
            end
            if type(name) == "string" and connected then
                local full = ns.FullName(name)
                if full then list[full] = true end
            end
        end
    end)
    return ok and list or {}
end

local function IsFriend(name)
    return friendOnline and friendOnline[name] or OnlineFriends()[name] or false
end

-- In our guild or group anyway? Then they get everything through that channel.
local function SharesChannel(name)
    local ok, shared = pcall(function()
        if (IsInGroup() and (UnitInParty(name) or UnitInRaid(name))) then return true end
        if IsInGuild() and C_GuildInfo and C_GuildInfo.MemberExistsByName then
            return C_GuildInfo.MemberExistsByName(name) and true or false
        end
        return false
    end)
    return ok and shared
end

local function AskFriend(name)
    local now = GetTime()
    if friendAsked[name] and now - friendAsked[name] < FRIEND_ASK_AGAIN then return end
    friendAsked[name] = now
    Enqueue("SYN", "WHISPER", name)
end

-- Ask all online friends who are not in our guild or group
local function AskFriends()
    if not FriendsEnabled() then return end
    friendOnline = OnlineFriends()
    for name in pairs(friendOnline) do
        if name:lower() ~= ns.me:lower() and not SharesChannel(name) then AskFriend(name) end
    end
end

-- A friend came online: ask them (only after the login sync ran)
function ns.OnFriendListUpdate()
    if not friendOnline or not FriendsEnabled() then return end
    local now = OnlineFriends()
    for name in pairs(now) do
        if not friendOnline[name] and not SharesChannel(name) then AskFriend(name) end
    end
    for name in pairs(friendPeers) do
        if not now[name] then friendPeers[name] = nil end
    end
    friendOnline = now
end

local function NoteFriendPeer(name)
    if FriendsEnabled() and IsFriend(name) then friendPeers[name] = true end
end

-- Live messages: guild/group as before, plus every friend peer by whisper
local function BroadcastAll(msg)
    Broadcast(msg)
    if not FriendsEnabled() then return end
    for name in pairs(friendPeers) do
        if not SharesChannel(name) then Enqueue(msg, "WHISPER", name) end
    end
end
ns.BroadcastAll = BroadcastAll

-- A friend who went offline a moment ago would make the game print "No player
-- named ... is currently playing" for our invisible whisper; hide only those.
do
    local fmt = type(ERR_CHAT_PLAYER_NOT_FOUND_S) == "string" and ERR_CHAT_PLAYER_NOT_FOUND_S
    if fmt and ChatFrame_AddMessageEventFilter then
        local pattern = "^" .. fmt:gsub("([%(%)%.%%%+%-%*%?%[%]%^%$])", "%%%1"):gsub("%%%%s", "(.+)") .. "$"
        pcall(ChatFrame_AddMessageEventFilter, "CHAT_MSG_SYSTEM", function(_, _, text)
            if type(text) ~= "string" then return false end
            local name = text:match(pattern)
            name = name and ns.FullName(name)
            if name and (friendAsked[name] or friendPeers[name]) then
                friendPeers[name] = nil
                return true
            end
            return false
        end)
    end
end

function ns.CountFriendPeers()
    local n = 0
    for _ in pairs(friendPeers) do n = n + 1 end
    return n
end

function ns.SetFriendsSync(on)
    ns.db.settings.friendsSync = on and true or false
    if on then
        friendAsked = {}
        AskFriends()
    else
        friendPeers = {}
    end
end

-- "V|key|score|tags|time"; score 0 means "vote deleted"
local function VoteMessage(key, v)
    return string.format("V|%s|%d|%s|%d", key, v.s, ns.SerializeTags(v.tags), v.ts)
end

-- ---------------------------------------------------------------
-- Incremental sync (since v0.4)
--   requester -> everyone:   SYN
--   responder -> requester:  HI|<time of its newest own vote>        (whisper)
--   requester -> responder:  GET|<since>   only if that is newer than
--                            what we already have from them          (whisper)
--   responder -> requester:  V|...  own votes with time >= since, oldest first,
--                            at most MAX_SYNC_VOTES, then END|<last time>|<more>
-- The requester remembers per responder up to which time it is complete
-- (ns.db.sync[name]). Live votes don't move that mark, so votes missed while
-- offline are never skipped. Clients before 0.4 still get a full reply to "REQ".
-- ---------------------------------------------------------------
local function OwnVotesSince(since)
    local list = {}
    for key, votes in pairs(ns.db.votes) do
        local v = votes[ns.me]
        if v and v.ts >= since then list[#list + 1] = { key, v } end
    end
    table.sort(list, function(a, b) return a[2].ts < b[2].ts end)
    return list
end

local function NewestOwnTs()
    local newest = 0
    for _, votes in pairs(ns.db.votes) do
        local v = votes[ns.me]
        if v and v.ts > newest then newest = v.ts end
    end
    return newest
end

function ns.RequestSync(manual)
    Broadcast("SYN")
    if manual then friendAsked = {} end
    AskFriends()
end

-- ---------------------------------------------------------------
-- Rating: 0.5-5 stars in half steps, stored internally as 1-10
-- ---------------------------------------------------------------

-- "3.5" / "3,5" -> 3.5; nil if not a number
function ns.ParseStars(text)
    return tonumber((tostring(text or ""):gsub(",", ".")))
end

-- 3 -> "3", 3.5 -> "3.5" (or "3,5" in German)
function ns.FormatStars(stars)
    if stars == math.floor(stars) then return tostring(math.floor(stars)) end
    return (string.format("%.1f", stars):gsub("%.", L.DECIMAL))
end

local NoteRated  -- judge ranks, defined further below

function ns.Rate(key, stars, tags)
    if not key then ns.Print(L.NO_TARGET) return end
    local reason = ns.OwnReason(key)
    if reason then ns.Print(reason) return end
    stars = ns.ParseStars(stars)
    local half = stars and stars * 2
    if not half or half < 1 or half > 10 or half ~= math.floor(half) then
        ns.Print(L.STARS_RANGE) return
    end
    local clean = {}
    for t in pairs(tags or {}) do
        if VALID_TAG[t] then clean[t] = true end
    end

    ns.db.votes[key] = ns.db.votes[key] or {}
    local v = { s = half, tags = clean, ts = time() }
    ns.db.votes[key][ns.me] = v
    BroadcastAll(VoteMessage(key, v))
    NoteRated(key)
    ns.Print(string.format(L.RATED, ns.ShortName(key), ns.FormatStars(stars),
        ns.Plural(stars, L.STAR, L.STARS), ns.ScoreLine(key)))
end

-- Deleting keeps an empty marker (s = 0) so the deletion reaches the others
function ns.DeleteVote(key, quiet)
    if not key then ns.Print(L.NO_TARGET) return end
    if not ns.MyVote(key) then
        if not quiet then ns.Print(string.format(L.NO_VOTE, ns.ShortName(key))) end
        return
    end
    local v = { s = 0, tags = {}, ts = time() }
    ns.db.votes[key][ns.me] = v
    BroadcastAll(VoteMessage(key, v))
    if not quiet then ns.Print(string.format(L.VOTE_DELETED, ns.ShortName(key))) end
end

local function OptMessage()
    return string.format("OPT|%d|%d", ns.Setting("optOut") and 1 or 0, ns.db.optOutTs or 0)
end

-- Tell guild and group about our choice (only once we ever made one)
function ns.BroadcastOptOut()
    if ns.db.optOutTs then BroadcastAll(OptMessage()) end
end

function ns.SetOptOut(on)
    ns.db.settings.optOut = on and true or false
    ns.db.optOutTs = time()
    ns.BroadcastOptOut()
    ns.Print(on and L.OPTOUT_ON or L.OPTOUT_OFF)
end

-- ---------------------------------------------------------------
-- Judge ranks (since 1.2): every name you ever rated counts once, per
-- character. The 14 ranks follow the old PvP ranks of your faction.
-- The count is shared with guild, group and friend peers:
--   J|<count>|<H/A>     (J|-1|… = "don't list me")
-- ---------------------------------------------------------------
local JUDGE_STEPS = { 1, 5, 10, 20, 30, 40, 50, 75, 100, 150, 200, 250, 500, 1000 }
ns.JUDGE_STEPS = JUDGE_STEPS
local JUDGE_ICON = "Interface\\PvPRankBadges\\PvPRank%02d"
local JUDGE_SEND_DELAY = 30     -- seconds: new ratings are shared bundled, not one by one
local judgeCount = 0
local judgeSendPending = false

-- 0 = no rank yet, 1..14
function ns.JudgeRank(n)
    local r = 0
    for i, step in ipairs(JUDGE_STEPS) do
        if n >= step then r = i end
    end
    return r
end

function ns.JudgeIcon(r, size)
    if not r or r < 1 then return "" end
    return "|T" .. string.format(JUDGE_ICON, r) .. ":" .. (size or 0) .. "|t"
end

function ns.JudgeName(r, faction)
    if not r or r < 1 then return nil end
    return ((faction == "A") and L.JUDGE_A or L.JUDGE_H)[r]
end

function ns.MyFaction()
    local ok, f = pcall(UnitFactionGroup, "player")
    return (ok and f == "Alliance") and "A" or "H"
end

function ns.MyJudgeCount() return judgeCount end

-- { n = count, f = "H"/"A" } of a player, or nil if unknown/hidden
function ns.JudgeInfo(name)
    if not name or not ns.db then return nil end
    if ns.me and name:lower() == ns.me:lower() then
        return { n = judgeCount, f = ns.MyFaction(), me = true }
    end
    return ns.db.judges[name]
end

-- All known judges incl. ourselves, most names first
function ns.JudgeList()
    local list = {}
    for name, j in pairs(ns.db.judges) do
        if j.n > 0 then list[#list + 1] = { name = name, n = j.n, f = j.f } end
    end
    if judgeCount > 0 then list[#list + 1] = { name = ns.me, n = judgeCount, f = ns.MyFaction(), me = true } end
    table.sort(list, function(a, b)
        if a.n ~= b.n then return a.n > b.n end
        return a.name < b.name
    end)
    return list
end

-- "13 more to <rank>" / "highest rank"
function ns.JudgeNextText(n, faction)
    local r = ns.JudgeRank(n)
    local step = JUDGE_STEPS[r + 1]
    if not step then return L.JUDGE_MAX end
    return string.format(L.JUDGE_NEXT, step - n, ns.JudgeName(r + 1, faction))
end

local function JudgeMessage()
    if not ns.Setting("showInJudges") then return "J|-1|" .. ns.MyFaction() end
    return "J|" .. judgeCount .. "|" .. ns.MyFaction()
end

-- ---------------------------------------------------------------
-- Discord link (since 1.2): "/ns discord CODE" shares a code from the
-- NameScore Discord bot with guild, group and friend peers:  DC|<code>
-- Whoever runs the bot's uploader has it in their saved variables; the bot
-- then knows which character belongs to which Discord account.
-- ---------------------------------------------------------------
local LINK_SHARE_DAYS = 14      -- own code is shared again at login for this long
local LINK_KEEP_DAYS = 30       -- codes of others are kept for this long

local function ValidCode(code)
    return type(code) == "string" and #code >= 4 and #code <= 12 and code:match("^%w+$") ~= nil
end

local function OwnLinkMessage()
    local link = ns.db.links[ns.me]
    if link and ValidCode(link.c) and time() - (link.ts or 0) < LINK_SHARE_DAYS * 86400 then
        return "DC|" .. link.c
    end
end

function ns.SetDiscordCode(code)
    code = code and code:upper()
    if not ValidCode(code) then
        ns.Print(L.DISCORD_USAGE)
        return
    end
    ns.db.links[ns.me] = { c = code, ts = time() }
    BroadcastAll("DC|" .. code)
    ns.Print(string.format(L.DISCORD_SENT, code))
end

function ns.BroadcastLink()
    local msg = OwnLinkMessage()
    if msg then BroadcastAll(msg) end
end

function ns.BroadcastJudge()
    judgeSendPending = false
    if judgeCount > 0 or not ns.Setting("showInJudges") then BroadcastAll(JudgeMessage()) end
end

-- Count all names this character ever rated (also from before 1.2)
local function CountJudge()
    ns.db.rated[ns.me] = ns.db.rated[ns.me] or {}
    local mine = ns.db.rated[ns.me]
    for key, votes in pairs(ns.db.votes) do
        local v = votes[ns.me]
        if v and v.s > 0 then mine[key] = true end
    end
    judgeCount = 0
    for _ in pairs(mine) do judgeCount = judgeCount + 1 end
end

NoteRated = function(key)
    local mine = ns.db.rated[ns.me]
    if not mine or mine[key] then return end
    mine[key] = true
    local before = ns.JudgeRank(judgeCount)
    judgeCount = judgeCount + 1
    local after = ns.JudgeRank(judgeCount)
    if after > before then
        ns.Print(string.format(L.JUDGE_RANKUP, ns.JudgeIcon(after, 16) .. " |cffffd100" ..
            ns.JudgeName(after, ns.MyFaction()) .. "|r", judgeCount))
        pcall(PlaySound, 888)  -- level up sound
    end
    if not judgeSendPending and ns.Setting("showInJudges") then
        judgeSendPending = true
        C_Timer.After(JUDGE_SEND_DELAY, ns.BroadcastJudge)
    end
end

function ns.SetShowInJudges(on)
    ns.db.settings.showInJudges = on and true or false
    BroadcastAll(JudgeMessage())
end

function ns.PrintJudges()
    local n, f = judgeCount, ns.MyFaction()
    local r = ns.JudgeRank(n)
    if r > 0 then
        ns.Print(string.format(L.JUDGE_YOU, ns.JudgeIcon(r, 16) .. " |cffffd100" .. ns.JudgeName(r, f) .. "|r", n))
    else
        ns.Print(L.JUDGE_NONE)
    end
    DEFAULT_CHAT_FRAME:AddMessage("   |cffaaaaaa" .. ns.JudgeNextText(n, f) .. "|r")
    local list = ns.JudgeList()
    if #list > 1 then
        DEFAULT_CHAT_FRAME:AddMessage("   " .. L.JUDGE_TITLE)
        for i = 1, math.min(5, #list) do
            local j = list[i]
            DEFAULT_CHAT_FRAME:AddMessage(string.format("   %d. %s %s |cffaaaaaa(%d)|r", i,
                ns.JudgeIcon(ns.JudgeRank(j.n), 14), ns.ShortName(j.name), j.n))
        end
    end
end

-- ---------------------------------------------------------------
-- Receiving
-- ---------------------------------------------------------------
-- ---------------------------------------------------------------
-- How many online guild members use NameScore. Only a number is shown; the
-- names are kept in memory for the few seconds of a count and never saved.
--   requester -> guild:      PING
--   everyone  -> requester:  PONG|<version>   (whisper)
-- Versions before 0.6 don't answer PING, so guild members who sent any
-- NameScore message in the guild channel recently are counted as "older".
-- ---------------------------------------------------------------
local RECENT = 10 * 60          -- "recently" for the older versions, in seconds
local COUNT_WAIT = 5            -- seconds to collect answers
local pongs = {}                -- name -> true, only during a count
local guildSeen = {}            -- name -> time of their last guild message (memory only)
local lastPingReply = {}
local counting = false

do
    local getMeta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
    local ok, version = pcall(function() return getMeta and getMeta(ADDON_NAME, "Version") end)
    ns.VERSION = (ok and type(version) == "string" and version) or "?"
end

local function OnlineGuildMembers()
    local ok, total, online = pcall(GetNumGuildMembers)
    if ok and type(online) == "number" and online > 0 then return online end
    return nil
end

-- Starts a count; calls done(users, older, online) when finished
function ns.CountGuildUsers(done)
    if not IsInGuild() then if done then done(nil) end return end
    if counting then return end
    counting = true
    pongs = {}
    if C_GuildInfo and C_GuildInfo.GuildRoster then pcall(C_GuildInfo.GuildRoster) end
    Enqueue("PING", "GUILD")
    C_Timer.After(COUNT_WAIT, function()
        counting = false
        local users, older = 1, 0          -- 1 = yourself
        for _ in pairs(pongs) do users = users + 1 end
        local now = time()
        for name, seen in pairs(guildSeen) do
            if now - seen <= RECENT and not pongs[name] then
                users, older = users + 1, older + 1
            end
        end
        pongs = {}
        ns.guildCount = { users = users, older = older, online = OnlineGuildMembers(), at = now }
        if done then done(users, older, ns.guildCount.online) end
    end)
end

function ns.GuildCountText(c)
    c = c or ns.guildCount
    if not c then return nil end
    local text
    if c.online and c.online >= c.users then
        text = string.format(L.USERS_RESULT, c.users, c.online)
    else
        text = string.format(L.USERS_RESULT_NOTOTAL, c.users)
    end
    if c.older > 0 then text = text .. string.format(L.USERS_OLDER, c.older) end
    return text
end

-- ---------------------------------------------------------------
-- Update notice: others tell us their version (VER|… at login, PONG|… in the
-- guild count). If someone runs a newer full release, we say so once per version.
-- Betas never trigger it, and older clients simply ignore VER messages.
-- ---------------------------------------------------------------

-- "v1.2.3" / "1.2.3-beta4" -> { 1, 2, 3, pre = 4 }  (pre = nil for a full release)
local function ParseVersion(v)
    if type(v) ~= "string" then return nil end
    local a, b, c, rest = v:match("^v?(%d+)%.(%d+)%.(%d+)(.*)$")
    if not a then return nil end
    local pre = rest:match("^%-%a+(%d*)$")
    if rest ~= "" and not pre then return nil end
    return { tonumber(a), tonumber(b), tonumber(c), pre = pre and (tonumber(pre) or 0) or nil }
end

-- true if version x is newer than version y
local function IsNewer(x, y)
    for i = 1, 3 do
        if x[i] ~= y[i] then return x[i] > y[i] end
    end
    if x.pre == nil then return y.pre ~= nil end   -- release beats its betas
    if y.pre == nil then return false end
    return x.pre > y.pre
end

function ns.NoteVersion(version)
    local theirs, mine = ParseVersion(version), ParseVersion(ns.VERSION)
    if not theirs or not mine or theirs.pre then return end   -- only full releases
    if not IsNewer(theirs, mine) then return end
    local best = ns.newerVersion and ParseVersion(ns.newerVersion)
    if best and not IsNewer(theirs, best) then return end
    ns.newerVersion = version:gsub("^v", "")
    if ns.db.updateNoticeFor ~= ns.newerVersion then
        ns.db.updateNoticeFor = ns.newerVersion
        ns.Print(string.format(L.UPDATE_AVAILABLE, ns.newerVersion, (ns.VERSION:gsub("^v", ""))))
    end
end

function ns.BroadcastVersion()
    if ParseVersion(ns.VERSION) then Broadcast("VER|" .. ns.VERSION) end
end

function ns.PrintGuildUsers()
    if not IsInGuild() then ns.Print(L.USERS_NO_GUILD) return end
    ns.Print(L.USERS_COUNTING)
    ns.CountGuildUsers(function() ns.Print(ns.GuildCountText()) end)
end

local function HandleMessage(msg, sender, chatType)
    sender = ns.FullName(sender)
    -- Ignore our own echo from the guild/group channel
    if not sender or sender:lower() == ns.me:lower() then return end
    if chatType == "GUILD" then guildSeen[sender] = time() end

    if msg == "PING" then
        -- Someone in our guild counts NameScore users: answer with our version
        if chatType ~= "GUILD" then return end
        local now = GetTime()
        if lastPingReply[sender] and now - lastPingReply[sender] < 30 then return end
        lastPingReply[sender] = now
        Enqueue("PONG|" .. ns.VERSION, "WHISPER", sender)
    elseif msg:sub(1, 5) == "PONG|" then
        if counting then pongs[sender] = true end
        ns.NoteVersion(msg:sub(6))
    elseif msg:sub(1, 4) == "VER|" then
        ns.NoteVersion(msg:sub(5))
    elseif msg:sub(1, 3) == "DC|" then
        -- Discord link code of the sender (for the NameScore Discord bot)
        local code = msg:sub(4)
        if ValidCode(code) then ns.db.links[sender] = { c = code:upper(), ts = time() } end
    elseif msg:sub(1, 2) == "J|" then
        -- How many names the sender rated (judges list); -1 = don't list me
        local n, f = msg:match("^J|(%-?%d+)|([HA])$")
        n = tonumber(n)
        if not n then return end
        if n < 0 then
            ns.db.judges[sender] = nil
        elseif n <= 100000 then
            ns.db.judges[sender] = { n = n, f = f, ts = time() }
        end
    elseif msg:sub(1, 2) == "V|" then
        local key, s, tagStr, ts = msg:match("^V|([^|]+)|(%d+)|([%a,]*)|(%d+)$")
        s, ts = tonumber(s), tonumber(ts)
        if not key or not s or s > 10 then return end
        if ts > time() + 300 then return end              -- timestamp from the future
        if ts < time() - MAX_AGE then return end          -- too old, would be removed anyway
        if key:lower() == sender:lower() then return end  -- no self-rating
        local kind, _, owner = ns.ParseKey(key)
        if kind == "pet" and owner:lower() == sender:lower() then return end
        ns.db.votes[key] = ns.db.votes[key] or {}
        local old = ns.db.votes[key][sender]
        if not old or ts > old.ts then
            -- A vote only counts for its sender -> nobody can fake votes for others
            ns.db.votes[key][sender] = { s = s, tags = ns.ParseTags(tagStr), ts = ts }
        end
    elseif msg == "SYN" then
        -- Someone wants to sync: tell them how new our latest own vote is
        local now = GetTime()
        if lastReq[sender] and now - lastReq[sender] < 60 then return end
        lastReq[sender] = now
        if chatType == "WHISPER" then NoteFriendPeer(sender) end
        if ns.db.optOutTs then Enqueue(OptMessage(), "WHISPER", sender) end
        if judgeCount > 0 and ns.Setting("showInJudges") then Enqueue(JudgeMessage(), "WHISPER", sender) end
        local linkMsg = OwnLinkMessage()
        if linkMsg then Enqueue(linkMsg, "WHISPER", sender) end
        local newest = NewestOwnTs()
        if newest > 0 then Enqueue("HI|" .. newest, "WHISPER", sender) end
    elseif msg:sub(1, 4) == "OPT|" then
        -- Someone opts out of (or back into) being rated; newest choice wins
        local on, ts = msg:match("^OPT|([01])|(%d+)$")
        ts = tonumber(ts)
        if not ts or ts > time() + 300 then return end
        local old = ns.db.optout[sender]
        if not old or ts > old.ts then
            -- Votes are only hidden, not deleted: after an opt-in everything is back
            ns.db.optout[sender] = { on = on == "1", ts = ts }
        end
    elseif msg:sub(1, 3) == "HI|" then
        -- Only ask for votes if they have something we haven't got yet
        local newest = tonumber(msg:match("^HI|(%d+)$"))
        if chatType == "WHISPER" and friendAsked[sender] then NoteFriendPeer(sender) end
        local mark = ns.db.sync[sender] or 0
        if newest and newest > mark then Enqueue("GET|" .. mark, "WHISPER", sender) end
    elseif msg:sub(1, 4) == "GET|" then
        local since = tonumber(msg:match("^GET|(%d+)$"))
        if not since then return end
        local list = OwnVotesSince(since)
        local n = math.min(#list, MAX_SYNC_VOTES)
        for i = 1, n do Enqueue(VoteMessage(list[i][1], list[i][2]), "WHISPER", sender) end
        local last = n > 0 and list[n][2].ts or since
        Enqueue(string.format("END|%d|%d", last, #list > n and 1 or 0), "WHISPER", sender)
    elseif msg:sub(1, 4) == "END|" then
        -- All votes up to `last` received: remember it, continue if there is more
        local last, more = msg:match("^END|(%d+)|([01])$")
        last = tonumber(last)
        if not last or last > time() + 300 then return end
        if last > (ns.db.sync[sender] or 0) then ns.db.sync[sender] = last end
        if more == "1" then Enqueue("GET|" .. last, "WHISPER", sender) end
    elseif msg == "REQ" then
        -- Request from a version before 0.4: reply with all our votes, newest first
        local now = GetTime()
        if lastReq[sender] and now - lastReq[sender] < 120 then return end
        lastReq[sender] = now
        local mine = OwnVotesSince(0)
        for i = #mine, math.max(1, #mine - MAX_SYNC_VOTES + 1), -1 do
            Enqueue(VoteMessage(mine[i][1], mine[i][2]), "WHISPER", sender)
        end
    end
end

-- ---------------------------------------------------------------
-- Saved data maintenance
-- ---------------------------------------------------------------

-- Convert votes from v0.1 (single tag field "t") to the current format
local function MigrateDB(db)
    for _, votes in pairs(db.votes) do
        for _, v in pairs(votes) do
            if v.t ~= nil then
                v.tags = v.tags or {}
                if VALID_TAG[v.t] then v.tags[v.t] = true end
                v.t = nil
            end
            v.tags = v.tags or {}
            v.ts = v.ts or 0
        end
    end
end

-- Convert player keys to the canonical format and merge duplicates,
-- including own echo votes stored by earlier versions (newest vote wins)
local function NormalizeDB(db)
    local myLower = ns.me:lower()
    local normalized = {}
    for key, votes in pairs(db.votes) do
        local k = key
        if ns.ParseKey(key) == "player" then k = ns.FullName(key) end
        if k then
            normalized[k] = normalized[k] or {}
            for voter, v in pairs(votes) do
                local vk = ns.FullName(voter)
                if vk then
                    if vk:lower() == myLower then vk = ns.me end
                    local old = normalized[k][vk]
                    if not old or v.ts > old.ts then normalized[k][vk] = v end
                end
            end
        end
    end
    db.votes = normalized
end

-- Remove votes older than MAX_AGE and names without any votes left
local function PruneDB(db)
    local limit = time() - MAX_AGE
    for key, votes in pairs(db.votes) do
        for voter, v in pairs(votes) do
            if v.ts < limit then votes[voter] = nil end
        end
        if next(votes) == nil then db.votes[key] = nil end
    end
    -- Judges not heard of for as long are dropped from the list
    for name, j in pairs(db.judges or {}) do
        if (j.ts or 0) < limit then db.judges[name] = nil end
    end
    local linkLimit = time() - LINK_KEEP_DAYS * 86400
    for name, l in pairs(db.links or {}) do
        if (l.ts or 0) < linkLimit then db.links[name] = nil end
    end
end

-- ---------------------------------------------------------------
-- Slash commands
-- ---------------------------------------------------------------
local CMD = {
    gilde = "guild", guild = "guild",
    ["löschen"] = "delete", loeschen = "delete", delete = "delete",
    top = "hall", liste = "hall", list = "hall", ruhmeshalle = "hall",
    optionen = "options", options = "options", config = "options",
    check = "check", sync = "sync", min = "min",
    badge = "badge", own = "own", eigene = "own", elvui = "elvui",
    minimap = "minimap", karte = "minimap",
    ich = "me", me = "me", moi = "me", yo = "me",
    optout = "optout", privat = "optout", private = "optout",
    optin = "optin", ["öffentlich"] = "optin", oeffentlich = "optin", public = "optin",
    discord = "discord",
    richter = "judges", judges = "judges", juges = "judges", jueces = "judges", rang = "judges", rank = "judges",
    freunde = "friends", friends = "friends", amis = "friends", amigos = "friends",
    nutzer = "users", users = "users", utilisateurs = "users", usuarios = "users",
    ["größe"] = "size", groesse = "size", size = "size", taille = "size", ["tamaño"] = "size", tamano = "size",
}

local function TargetGuildKey()
    local ok, key = pcall(ns.UnitGuildKey, "target")
    return ok and key or nil
end

SLASH_NAMESCORE1 = "/ns"
SLASH_NAMESCORE2 = "/namescore"
SlashCmdList.NAMESCORE = function(input)
    local args, raw = {}, {}
    for w in (input or ""):gmatch("%S+") do
        raw[#raw + 1] = w
        args[#args + 1] = w:lower()
    end
    local cmd = CMD[args[1] or ""] or args[1] or ""

    if cmd == "" then
        ns.OpenRating(ns.TargetKey())
    elseif ns.ParseStars(cmd) then
        local tags = {}
        for i = 2, #args do
            local t = TAG_ALIAS[args[i]]
            if t then tags[t] = true end
        end
        ns.Rate(ns.TargetKey(), cmd, tags)
    elseif cmd == "guild" then
        local key = TargetGuildKey()
        if key then ns.OpenRating(key) else ns.Print(L.NO_GUILD) end
    elseif cmd == "delete" then
        if args[2] == "gilde" or args[2] == "guild" then
            ns.DeleteVote(TargetGuildKey())
        else
            ns.DeleteVote(ns.TargetKey())
        end
    elseif cmd == "check" and raw[2] then
        local t = ns.FindKey(table.concat(raw, " ", 2))
        ns.Print(ns.ShortName(t) .. ": " .. ns.ScoreLine(t))
    elseif cmd == "sync" then
        ns.RequestSync(true)
        ns.Print(L.SYNC_REQUESTED)
    elseif cmd == "size" then
        local SIZES = {
            ["1"] = 1, klein = 1, small = 1, petit = 1, ["pequeño"] = 1, pequeno = 1,
            ["2"] = 2, normal = 2,
            ["3"] = 3, ["groß"] = 3, gross = 3, large = 3, grand = 3, grande = 3,
        }
        local size = SIZES[args[2] or ""]
        if size then
            ns.db.settings.badgeSize = size
            ns.Print(string.format(L.SIZE_SET, ns.SizeLabel(size)))
        else
            ns.Print(L.HELP_SIZE)
        end
    elseif cmd == "users" then
        ns.PrintGuildUsers()
    elseif cmd == "optout" then
        if ns.Setting("optOut") then ns.Print(L.OPTOUT_ALREADY) else ns.SetOptOut(true) end
    elseif cmd == "optin" then
        if not ns.Setting("optOut") then ns.Print(L.OPTIN_ALREADY) else ns.SetOptOut(false) end
    elseif cmd == "me" then
        ns.PrintMyStats()
    elseif cmd == "hall" then
        ns.ToggleHall()
    elseif cmd == "options" then
        ns.OpenOptions()
    elseif cmd == "min" and tonumber(args[2]) then
        local n = math.max(1, math.min(5, math.floor(tonumber(args[2]))))
        ns.db.settings.minVotes = n
        ns.Print(string.format(L.MIN_SET, n))
    elseif cmd == "badge" then
        ns.ToggleSetting("showBadge", L.OPT_BADGE)
    elseif cmd == "own" then
        ns.ToggleSetting("showOwn", L.OPT_OWN)
    elseif cmd == "elvui" then
        ns.ToggleSetting("elvSkin", L.OPT_ELVUI)
    elseif cmd == "discord" then
        ns.SetDiscordCode(raw[2])
    elseif cmd == "judges" then
        ns.PrintJudges()
    elseif cmd == "friends" then
        ns.SetFriendsSync(not ns.Setting("friendsSync"))
        ns.Print(L.OPT_FRIENDS .. ": " .. (ns.Setting("friendsSync") and "|cff1eff00" .. L.ON .. "|r" or "|cffff4040" .. L.OFF .. "|r"))
    elseif cmd == "minimap" then
        ns.SetMinimapShown(not ns.Setting("showMinimap"))
        ns.Print(L.OPT_MINIMAP .. ": " .. (ns.Setting("showMinimap") and "|cff1eff00" .. L.ON .. "|r" or "|cffff4040" .. L.OFF .. "|r"))
    else
        ns.Print(L.HELP_HEADER)
        ns.Print(L.HELP_OPEN)
        ns.Print(L.HELP_RATE)
        ns.Print(L.HELP_GUILD)
        ns.Print(L.HELP_DELETE)
        ns.Print(L.HELP_CHECK)
        ns.Print(L.HELP_HALL)
        ns.Print(L.HELP_ME)
        ns.Print(L.HELP_OPTOUT)
        ns.Print(L.HELP_USERS)
        ns.Print(L.HELP_OPTIONS)
        ns.Print(L.HELP_SIZE)
        ns.Print(L.HELP_MINIMAP)
        ns.Print(L.HELP_JUDGES)
        ns.Print(L.HELP_DISCORD)
        ns.Print(L.HELP_FRIENDS)
        ns.Print(L.HELP_SYNC)
    end
end

-- ---------------------------------------------------------------
-- Events
-- ---------------------------------------------------------------
local ev = CreateFrame("Frame")
ev:RegisterEvent("ADDON_LOADED")
ev:RegisterEvent("PLAYER_LOGIN")
ev:RegisterEvent("CHAT_MSG_ADDON")
ev:RegisterEvent("GROUP_JOINED")
ev:RegisterEvent("FRIENDLIST_UPDATE")

ev:SetScript("OnEvent", function(_, event, ...)
    if event == "ADDON_LOADED" and ... == ADDON_NAME then
        NameScoreDB = NameScoreDB or {}
        ns.db = NameScoreDB
        ns.db.votes = ns.db.votes or {}
        ns.db.settings = ns.db.settings or {}
        ns.db.sync = ns.db.sync or {}       -- per sender: complete up to this time
        ns.db.optout = ns.db.optout or {}   -- per player: { on = bool, ts = time }
        ns.db.rated = ns.db.rated or {}     -- per own character: { [key] = true }, never pruned
        ns.db.judges = ns.db.judges or {}   -- per player: { n = names rated, f = "H"/"A", ts = time }
        ns.db.links = ns.db.links or {}     -- per player: { c = Discord link code, ts = time }
        ns.db.chars = ns.db.chars or {}     -- own characters: { f = "H"/"A" } (for the Discord bot)
        for k, v in pairs(ns.DEFAULTS) do
            if ns.db.settings[k] == nil then ns.db.settings[k] = v end
        end
        ns.db.useChannel = nil   -- leftover from v0.1/v0.2
        MigrateDB(ns.db)
        C_ChatInfo.RegisterAddonMessagePrefix(PREFIX)
        -- Report setup errors to BugSack/the error frame instead of hiding them
        local function Try(fn) if fn then local ok, err = pcall(fn); if not ok then geterrorhandler()(err) end end end
        Try(ns.BuildOptions)
    elseif event == "PLAYER_LOGIN" then
        ns.me = ns.FullName(UnitName("player"))
        -- Minimap button only now, when every addon is loaded: button collectors
        -- like OneForAll load after us and would otherwise miss it
        local ok, err = pcall(ns.BuildMinimap)
        if not ok then geterrorhandler()(err) end
        NormalizeDB(ns.db)
        PruneDB(ns.db)
        CountJudge()
        ns.db.chars[ns.me] = { f = ns.MyFaction() }
        -- Ask the server for the friend list, so it is there for the friends sync
        pcall(function() if C_FriendList and C_FriendList.ShowFriends then C_FriendList.ShowFriends() end end)
        C_Timer.After(8, function()
            -- Leave the sync channel used by earlier versions
            local id = GetChannelName(OLD_SYNC_CHANNEL)
            if id and id > 0 then LeaveChannelByName(OLD_SYNC_CHANNEL) end
            ns.BroadcastOptOut()
            ns.BroadcastVersion()
            ns.BroadcastJudge()
            ns.BroadcastLink()
            ns.RequestSync()
        end)
        C_Timer.After(20, function() ns.CountGuildUsers() end)
    elseif event == "FRIENDLIST_UPDATE" then
        if ns.me then ns.OnFriendListUpdate() end
    elseif event == "GROUP_JOINED" then
        C_Timer.After(3, function() ns.BroadcastOptOut(); ns.BroadcastVersion(); ns.BroadcastJudge(); ns.BroadcastLink(); ns.RequestSync() end)
    elseif event == "CHAT_MSG_ADDON" then
        local prefix, msg, chatType, sender = ...
        if prefix == PREFIX and ns.db and ns.me then HandleMessage(msg, sender, chatType) end
    end
end)
