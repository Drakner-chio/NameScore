"""Judge ranks – the same 14 steps and names as in the addon (Locale.lua)."""

STEPS = [1, 5, 10, 20, 30, 40, 50, 75, 100, 150, 200, 250, 500, 1000]

NAMES = {
    "de": {
        "H": ["Namensspäher", "Grunzer der Grammatik", "Waffenträger der Silben", "Schlachtrufer der Rechtschreibung",
              "Rottenmeister der Nachnamen", "Steingardist der Spitznamen", "Blutgardist der Wortspiele", "Zornbringer der Rufnamen",
              "Klingenmeister der Konsonanten", "Feldherr der Namen", "Sturmreiter der Lore", "Kriegsherr der Namensgebung",
              "Kriegsfürst des Wortwitzes", "Oberster Kriegsfürst der Namen"],
        "A": ["Namensgefreiter", "Fußknecht der Buchstaben", "Landsknecht der Silben", "Feldwebel der Rechtschreibung",
              "Fähnrich der Nachnamen", "Leutnant der Spitznamen", "Hauptmann der Wortspiele", "Kürassier der Rufnamen",
              "Ritter der Konsonanten", "Feldkommandant der Namen", "Rittmeister der Lore", "Marschall der Namensgebung",
              "Feldmarschall des Wortwitzes", "Großmarschall der Namen"],
    },
    "en": {
        "H": ["Scout of Names", "Grunt of Grammar", "Sergeant of Syllables", "Senior Sergeant of Spelling",
              "First Sergeant of Surnames", "Stone Guard of Nicknames", "Blood Guard of Puns", "Legionnaire of Callsigns",
              "Centurion of Consonants", "Champion of Names", "Lieutenant General of Lore", "General of Naming",
              "Warlord of Wordplay", "High Warlord of Names"],
        "A": ["Private of Pseudonyms", "Corporal of the Alphabet", "Sergeant of Syllables", "Master Sergeant of Spelling",
              "Sergeant Major of Surnames", "Knight of Nicknames", "Knight-Lieutenant of Puns", "Knight-Captain of Callsigns",
              "Knight-Champion of Consonants", "Lieutenant Commander of Names", "Commander of Lore", "Marshal of Naming",
              "Field Marshal of Wordplay", "Grand Marshal of Names"],
    },
}

# Item quality colours and an emoji per tier (role icons would need a server boost)
TIERS = [  # (up to rank, colour, emoji)
    (2, 0x9D9D9D, "📜"),   # Poor
    (4, 0xFFFFFF, "🪶"),   # Common
    (7, 0x1EFF00, "🗡️"),   # Uncommon
    (10, 0x0070DD, "🛡️"),  # Rare
    (13, 0xA335EE, "⚔️"),  # Epic
    (14, 0xFF8000, "👑"),  # Legendary
]


def rank_of(count):
    """0 = no rank yet, 1..14"""
    r = 0
    for i, step in enumerate(STEPS, 1):
        if count >= step:
            r = i
    return r


def tier(rank):
    for upto, colour, emoji in TIERS:
        if rank <= upto:
            return colour, emoji
    return TIERS[-1][1], TIERS[-1][2]


def rank_name(rank, faction, lang):
    if rank < 1:
        return None
    return NAMES.get(lang, NAMES["en"])["A" if faction == "A" else "H"][rank - 1]


def role_name(rank, faction, lang):
    return f"{tier(rank)[1]} {rank_name(rank, faction, lang)}"


# Rank names that were renamed: existing Discord roles are renamed on start
RENAMED = {
    "de": {"Zornbringer der Lettern": "Zornbringer der Rufnamen", "Kürassier der Lettern": "Kürassier der Rufnamen",
           "Kriegsherr der Nomenklatur": "Kriegsherr der Namensgebung", "Marschall der Nomenklatur": "Marschall der Namensgebung",
           "Steinwache der Spitznamen": "Steingardist der Spitznamen", "Blutwache der Wortspiele": "Blutgardist der Wortspiele"},
    "en": {"Legionnaire of Letters": "Legionnaire of Callsigns", "Knight-Captain of Letters": "Knight-Captain of Callsigns",
           "General of Nomenclature": "General of Naming", "Marshal of Nomenclature": "Marshal of Naming"},
}


def legacy_roles(lang):
    """{old role name: new role name}"""
    out = {}
    for old, new in RENAMED.get(lang, {}).items():
        for r in range(1, 15):
            for f in ("H", "A"):
                if rank_name(r, f, lang) == new:
                    out[f"{tier(r)[1]} {old}"] = role_name(r, f, lang)
    return out


def all_role_names(lang):
    return {role_name(r, f, lang) for r in range(1, 15) for f in ("H", "A")} | set(legacy_roles(lang))


def next_step(count):
    """(missing, next rank) or None at the top"""
    r = rank_of(count)
    if r >= len(STEPS):
        return None
    return STEPS[r] - count, r + 1


# ---------------------------------------------------------------- name scores
SCORE_RANKS = [  # (min score, colour, de, en) – like ns.RANKS in the addon
    (9.5, 0xFF8000, "Legendär", "Legendary"),
    (8.5, 0xA335EE, "Episch", "Epic"),
    (7.0, 0x0070DD, "Rar", "Rare"),
    (5.0, 0x1EFF00, "Selten", "Uncommon"),
    (3.0, 0xFFFFFF, "Verbreitet", "Common"),
    (0.0, 0x9D9D9D, "Schlecht", "Poor"),
]

TAGS = {
    "lustig": ("Lustig", "Funny"), "episch": ("Episch", "Epic"), "kreativ": ("Kreativ", "Creative"),
    "wortspiel": ("Wortspiel", "Wordplay"), "lore": ("Lore", "Lore"), "klassiker": ("Klassiker", "Classic"),
    "cute": ("Süß", "Cute"), "cringe": ("Cringe", "Cringe"),
}


def score_rank(avg, lang):
    """(label, colour) for a score 1..10"""
    for low, colour, de, en in SCORE_RANKS:
        if avg >= low:
            return (de if lang == "de" else en), colour
    return SCORE_RANKS[-1][2], SCORE_RANKS[-1][1]


def tag_label(tag, lang):
    pair = TAGS.get(tag)
    return (pair[0] if lang == "de" else pair[1]) if pair else tag
