"""The director: decides what each scene SHOWS.

board(script) returns one storyboard dict per scene (see CONTRACT.md). A story with an entry in
content/visuals.json (keyed by its title) gets that hand-written board; everything the entry leaves
out, and every story without an entry, is inferred from the scene's own words (setting, who, mood,
shot, say, say_en, show) with Hindi and English keyword tables, so stories written later still get
relevant pictures. A scene's own "visual" dict overrides both. Nothing here ever raises.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .. import config

SETS = ("road forest haveli oldroom corridor desk station bedroom kitchen rooftop well lift shop hospital village_lane bus_inside car_inside "
        "highway office cctv_room classroom riverbank lobby stairs courtyard").split()
LIGHTS = ("day", "dusk", "night", "dark")
CAMS = ("still", "push", "pull", "pan_left", "pan_right", "shake", "close")
POSES = "stand walk run point hold sit lie shock peek crouch knock back".split()
FACES = "neutral scared surprised happy angry sad serious sly".split()
LOOKS = "man man_old woman woman_old child host shadow ghost".split()
ANIMS = "none enter_left enter_right rise drop shake pulse glow swing spin fade_in".split()
FXS = "rain fog lightning flicker dust fireflies smoke speed_lines heartbeat".split()
TRANS = ("cut", "dip", "whip")
PROPS = ("bus car ambulance police_jeep bicycle phone ticket letter note photo key lock clock lantern torch candle diary book bed door window "
         "mirror intercom bell parrot dog cat leopard snake chai plate bag shoes saree ledger cctv_screen atm receipt gas_cylinder rope bucket "
         "chalk_mark footprints handprint doll effigy mannequin chair table tree gravestone_free_stone money envelope laptop fan switchboard "
         "radio ball umbrella").split()
INSERTABLE = set("ticket letter note photo key diary phone receipt money envelope doll effigy handprint footprints mirror cctv_screen clock ledger chalk_mark".split())
SLOTS = (.32, .68, .5)                    # cast members keep these places in every scene of a story
HOLDS = set("phone letter note photo ticket diary book key torch lantern receipt envelope".split())

SET_OF_SETTING = {"road": "road", "forest": "forest", "haveli": "haveli", "oldroom": "oldroom", "corridor": "corridor", "desk": "desk",
                  "station": "station", "bedroom": "bedroom", "kitchen": "kitchen", "rooftop": "rooftop", "cafe": "shop", "library": "oldroom",
                  "train": "station", "lift": "lift", "shop": "shop", "hospital": "hospital", "office": "office", "classroom": "classroom"}
# words that say where a scene happens (earliest match in the scene wins)
SET_WORDS = [
    ("lift", "लिफ्ट|लिफ़्ट|lift|elevator"), ("well", "कुआँ|कुएँ|कुआं|well"), ("rooftop", "छत पर|छत की|छत से|rooftop|terrace"),
    ("hospital", "अस्पताल|hospital|वार्ड|नर्स|ward"), ("bus_inside", "बस में|बस की सीट|bus seat|inside the bus|on the bus"),
    ("car_inside", "कार में|गाड़ी में|टैक्सी|car seat|in the car|taxi"), ("highway", "हाईवे|हाइवे|highway|expressway"),
    ("cctv_room", "सीसीटीवी|cctv|कंट्रोल रूम|control room"), ("classroom", "क्लास|कक्षा|स्कूल|classroom|school"),
    ("office", "दफ़्तर|दफ्तर|ऑफ़िस|ऑफिस|office|केबिन|cabin"), ("riverbank", "नदी|घाट|river|ghat"), ("lobby", "लॉबी|रिसेप्शन|होटल|lobby|reception|hotel"),
    ("stairs", "सीढ़ी|सीढ़ियाँ|सीढ़ियों|सीढी|stairs|staircase"), ("courtyard", "आँगन|आंगन|courtyard"), ("shop", "दुकान|शॉप|shop|store|बाज़ार|market"),
    ("village_lane", "गली|गाँव की|village lane|गांव की"), ("kitchen", "रसोई|किचन|kitchen"), ("bedroom", "बिस्तर|पलंग|बेडरूम|bedroom|सोने का कमरा"),
    ("station", "स्टेशन|अड्डा|अड्डे|station|bus stand|platform"), ("haveli", "हवेली|haveli|मंदिर|mansion"), ("forest", "जंगल|forest|woods"),
    ("corridor", "गलियारा|गलियारे|corridor|hallway"), ("road", "सड़क|रास्ते|road|street"),
]
PROP_WORDS = {
    "bus": "आख़िरी बस|बस आई|बस रुकी|बस में|बस की|बस से|बस का|बस ने|पुरानी बस|\\bbus\\b", "car": "कार|गाड़ी|\\bcar\\b|taxi|टैक्सी", "ambulance": "एम्बुलेंस|ambulance",
    "police_jeep": "पुलिस की गाड़ी|पुलिस जीप|police jeep|police car", "bicycle": "साइकिल|bicycle|\\bcycle\\b",
    "phone": "फ़ोन|फोन|मोबाइल|\\bphone\\b|\\bmobile\\b|कॉल|\\bcall\\b|मैसेज|message", "ticket": "टिकट|ticket", "letter": "चिट्ठी|ख़त|खत |पत्र|letter",
    "note": "पर्ची|चिट |\\bnote\\b|कागज़|कागज|paper", "photo": "तस्वीर|फ़ोटो|फोटो|\\bphoto|picture|फ्रेम", "key": "चाबी|चाबियाँ|\\bkeys?\\b",
    "lock": "ताला|ताले|\\block\\b", "clock": "घड़ी|घंटे की|\\bclock\\b|\\bwatch\\b|बारह बजे|तीन बजे", "lantern": "लालटेन|लैंप|lantern|\\blamp\\b|चिराग़|चिराग",
    "torch": "टॉर्च|torch|flashlight", "candle": "मोमबत्ती|दीया|दीपक|candle|\\bdiya\\b", "diary": "डायरी|diary|journal", "book": "किताब|पोथी|\\bbook\\b",
    "bed": "बिस्तर|पलंग|\\bbed\\b|चारपाई", "door": "दरवाज़ा|दरवाजा|दरवाज़े|दरवाजे|\\bdoors?\\b|दस्तक|किवाड़|knock", "window": "खिड़की|\\bwindow\\b",
    "mirror": "आईना|आइना|शीशा|दर्पण|\\bmirror\\b|आईने", "intercom": "इंटरकॉम|intercom", "bell": "घंटी|\\bbell\\b|घंटा", "parrot": "तोता|तोते|parrot",
    "dog": "कुत्ता|कुत्ते|\\bdog\\b", "cat": "बिल्ली|\\bcat\\b", "leopard": "तेंदुआ|तेंदुए|तेंदुआ|leopard|शेर|\\btiger\\b", "snake": "साँप|सांप|\\bsnake\\b",
    "chai": "चाय|\\btea\\b|chai", "plate": "थाली|खाना परोस|\\bplate\\b", "bag": "बैग|थैला|\\bbag\\b|झोला", "shoes": "जूते|चप्पल|\\bshoes?\\b|sandal",
    "saree": "साड़ी|दुपट्टा|चुनरी|\\bsaree\\b", "ledger": "बही|खाता बही|\\bledger\\b|रजिस्टर|register", "cctv_screen": "सीसीटीवी|\\bcctv\\b|फुटेज|footage|कैमरे",
    "atm": "एटीएम|\\batm\\b", "receipt": "रसीद|\\breceipt\\b|बिल ", "gas_cylinder": "सिलेंडर|cylinder", "rope": "रस्सी|\\brope\\b|फंदा",
    "bucket": "बाल्टी|\\bbucket\\b", "chalk_mark": "चॉक|खड़िया|chalk", "footprints": "पैरों के निशान|पदचिह्न|footprint|पैरों के", "handprint": "हाथ के निशान|हथेली|handprint|पंजे|पंजा",
    "doll": "गुड़िया|\\bdoll\\b", "effigy": "पुतला|\\beffigy\\b", "mannequin": "मैनिकिन|\\bmannequin\\b|पुतले", "chair": "कुर्सी|\\bchair\\b|झूला",
    "table": "\\btable\\b|मेज़|मेज ", "tree": "पेड़|\\btree\\b|बरगद|पीपल", "gravestone_free_stone": "क़ब्र|कब्र|समाधि|\\bgrave|पत्थर|\\bstone\\b|मज़ार",
    "money": "पैसे|रुपये|रुपए|नोट |\\bmoney\\b|\\bcash\\b|गहने", "envelope": "लिफ़ाफ़ा|लिफाफा|\\benvelope\\b|पार्सल|parcel", "laptop": "लैपटॉप|\\blaptop\\b|कंप्यूटर|computer|स्क्रीन|screen",
    "fan": "पंखा|\\bfan\\b", "switchboard": "स्विच|\\bswitch|बिजली का बोर्ड|मीटर|fuse", "radio": "रेडियो|\\bradio\\b|\\bspeaker\\b", "ball": "गेंद|\\bball\\b",
    "umbrella": "छाता|\\bumbrella\\b",
}
GHOST_WORDS = "भूत|आत्मा|रूह|चुड़ैल|प्रेत|ghost|spirit|witch|apparition|spectre|मरी हुई|मर चुकी|मर चुका|मृत"
SHADOW_WORDS = "साया|परछाई|परछाईं|छाया|आकृति|काली|shadow|figure|silhouette|अजनबी|stranger|अंधेरे में कोई"
EXTRA_WORDS = [("man_old", "बूढ़ा|बुज़ुर्ग|बुजुर्ग|दादा|चौकीदार|पुजारी|पंडित|old man|watchman"), ("woman_old", "बूढ़ी|दादी|नानी|old woman|grandmother"),
               ("woman", "लड़की|औरत|महिला|नर्स|girl|woman|bride|दुल्हन"), ("child", "बच्चा|बच्ची|बच्चे|child|kid|boy"),
               ("man", "कंडक्टर|ड्राइवर|पुलिस|इंस्पेक्टर|डॉक्टर|कंपाउंडर|दुकानदार|conductor|driver|doctor|police|clerk|guard|गार्ड")]
POSE_WORDS = [("knock", "दस्तक|खटखटा|knock"), ("run", "दौड़|भागा|भागी|भाग |भागने|\\brun\\b|\\bran\\b|chase|पीछा"), ("crouch", "छिप|झुक|crouch|\\bhid\\b|hide"),
              ("sit", "बैठ|बैठा|बैठी|\\bsat\\b|\\bsit"), ("lie", "लेट|सो गया|सो गई|सोया|सोई|\\blay\\b|lying|बेहोश|fainted"),
              ("point", "इशारा|दिखाया|देखो|उँगली|\\bpoint|ये देखो|look at"), ("peek", "झाँक|झांक|झलक|\\bpeek|चुपके|दरार|keyhole"), ("walk", "चल|\\bwalk|पहुँच|उतरा|उतरी|आया|आई ")]
FEAR_WORDS = "डर|काँप|कांप|चीख|ख़ौफ़|खौफ|सहम|सफ़ेद पड़|सफेद पड़|scream|fear|scared|terrified|horror|पसीना|सन्न"
ANGRY_WORDS = "ग़ुस्स|गुस्स|चिल्ला|angry|shout|दहाड़"
SAD_WORDS = "रो |रोने|रोई|रोया|आँसू|आंसू|उदास|\\bcry|\\bwept|sad|मातम"
HAPPY_WORDS = "हँस|हंस|मुस्कु|ख़ुश|खुश|\\bsmil|laugh|happy"
SLY_WORDS = "चालाक|कुटिल|\\bsly\\b|शरारत|चुपके से मुस्कु"
LIGHT_WORDS = [("dark", "बत्ती गुल|बिजली गई|घुप्प|घुप|blackout|pitch dark|power cut"), ("day", "सुबह|दोपहर|धूप|morning|noon|daylight|सूरज"),
               ("dusk", "शाम|सूरज ढल|गोधूलि|dusk|evening|sunset"), ("night", "रात|अंधेरा|अँधेरा|आधी रात|midnight|night")]
CUE = "देख|दिखा|पढ़|खोल|मिला|मिली|ये |यह |look|see|read|check|found|open"
FX_WORDS = [("rain", "बारिश|बरसात|\\brain"), ("lightning", "बिजली कड़|बिजली चमक|गरज|thunder|lightning"), ("smoke", "धुआँ|धुआं|\\bsmoke|आग|\\bfire\\b|जल"),
            ("flicker", "बत्ती|बल्ब|लालटेन|मोमबत्ती|टॉर्च|\\blight|flicker|tube"), ("fireflies", "जुगनू|firefl"), ("dust", "धूल|जाला|जाले|\\bdust|cobweb|पुराना|पुरानी|खंडहर"),
            ("heartbeat", "दिल|धड़क|heart|धक"), ("speed_lines", "दौड़|भागा|भागी|भाग |\\brun\\b|\\bran\\b|तेज़|speed|chase|पीछा")]
JUMP_WORDS = "अचानक|तभी|धड़ाम|एकदम|सहसा|suddenly|\\bthen\\b|bang|slam"
TIME_WORDS = "अगले दिन|अगली सुबह|दिन बाद|सालों|साल बाद|कुछ देर बाद|घंटे बाद|next day|next morning|days later|years|hours later|later that"
HOOK_ONLY_LIGHT = {"road": "night", "forest": "night"}


def _pos(text: str, pattern: str) -> int:
    m = re.search(pattern, text)
    return m.start() if m else -1


@lru_cache(maxsize=None)
def _rx(p: str):
    return re.compile(p, re.I)


def has(text: str, pattern: str) -> bool:
    return _rx(pattern).search(text) is not None


def first(text: str, table) -> str | None:
    best, who = 10 ** 9, None
    for name, pat in (table.items() if isinstance(table, dict) else table):
        m = _rx(pat).search(text)
        if m and m.start() < best:
            best, who = m.start(), name
    return who


def found(text: str, table: dict) -> list[str]:
    hits = []
    for name, pat in table.items():
        m = _rx(pat).search(text)
        if m:
            hits.append((m.start(), name))
    return [n for _, n in sorted(hits)]


# ------------------------------------------------------------------ helpers shared with the engine
def look_of(script: dict, ident: str) -> str:
    c = (script.get("cast") or {}).get(ident)
    if isinstance(c, dict) and c.get("look") in LOOKS:
        return c["look"]
    if ident in LOOKS:
        return ident
    low = str(ident).lower()
    for look in LOOKS:
        if low.startswith(look):
            return look
    rom = [("ghost", "bhoot|aatma|ghost|chudail|pret"), ("shadow", "saya|parchhai|shadow"), ("man_old", "chaukidar|baba|dada|pujari|pandit|buddha|uncle|chacha"),
           ("woman_old", "dadi|nani|buddhi|aunty"), ("child", "bachcha|bachchi|bacha|munna|chhotu|chhoti|kid|child"), ("woman", "ladki|aurat|nurse|girl|woman|bride")]
    return first(low, EXTRA_WORDS) or first(low, rom) or ("ghost" if has(low, GHOST_WORDS) else "man")


@lru_cache(maxsize=1)
def _visuals_cached(stamp: float) -> dict:
    try:
        return json.loads((config.CODE / "content" / "visuals.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def visuals() -> dict:
    try:
        return _visuals_cached((config.CODE / "content" / "visuals.json").stat().st_mtime)
    except OSError:
        return {}


def known_props() -> set:
    try:
        from . import props
        return set(PROPS) | set(props.names())
    except Exception:
        return set(PROPS)


# ------------------------------------------------------------------ normalising
def _num(v, lo, hi, d):
    try:
        return min(hi, max(lo, float(v)))
    except (TypeError, ValueError):
        return d


def sanitize(b, script: dict, k: int = 0) -> dict:
    """A complete, valid board for one scene whatever came in. Unknown names fall back to sensible ones."""
    b = b if isinstance(b, dict) else {}
    sc = script["scenes"][k] if k < len(script["scenes"]) else {}
    st = SET_OF_SETTING.get(sc.get("setting"), "oldroom")
    out = {"set": b.get("set") if b.get("set") in SETS else st,
           "light": b.get("light") if b.get("light") in LIGHTS else "night",
           "cam": b.get("cam") if b.get("cam") in CAMS else "push",
           "fx": [f for f in (b.get("fx") or []) if f in FXS][:4] if isinstance(b.get("fx"), (list, tuple)) else [],
           "actors": [], "props": [], "insert": None, "trans": b.get("trans") if b.get("trans") in TRANS else None}
    seen = set()
    for a in (b.get("actors") if isinstance(b.get("actors"), (list, tuple)) else []):
        if not isinstance(a, dict) or not a.get("id") or str(a["id"]) in seen:
            continue
        seen.add(str(a["id"])); x = _num(a.get("x"), .08, .92, .5)
        d = {"id": str(a["id"]), "x": x, "pose": a.get("pose") if a.get("pose") in POSES else "stand",
             "face": a.get("face") if a.get("face") in FACES else "neutral", "flip": bool(a.get("flip", x > .5)),
             "scale": _num(a.get("scale"), .4, 1.6, 1.0), "dy": _num(a.get("dy"), -200, 200, 0)}
        if a.get("look") in LOOKS:
            d["look"] = a["look"]
        out["actors"].append(d)
    kp = known_props()
    for p in (b.get("props") if isinstance(b.get("props"), (list, tuple)) else []):
        if not isinstance(p, dict) or p.get("name") not in kp:
            continue
        d = {"name": p["name"], "x": _num(p.get("x"), .05, .95, .72), "y": _num(p.get("y"), .2, .66, .55), "scale": _num(p.get("scale"), .3, 3, 1.0),
             "anim": p.get("anim") if p.get("anim") in ANIMS else "none"}
        if p.get("front"):
            d["front"] = True
        out["props"].append(d)
    ins = b.get("insert")
    out["insert"] = ins if isinstance(ins, str) and ins in kp else None
    if out["insert"]:
        out["actors"] = []
    return out


# ------------------------------------------------------------------ inference
def _text(s: dict) -> str:
    return " ".join(str(s.get(f) or "") for f in ("say", "say_en", "show", "show_en")).lower()


def infer(script: dict) -> list[dict]:
    sc = script["scenes"]; cast = script.get("cast") or {}
    ids = list(cast)
    slot = {i: SLOTS[n] for n, i in enumerate(ids[:3])}
    story = " ".join(_text(s) for s in sc)
    try:
        from . import props as _props
        ground_props = set(_props.GROUND)
    except Exception:
        ground_props = {"bus", "car", "ambulance", "police_jeep", "bed", "tree", "table", "chair", "door", "gravestone_free_stone", "mannequin", "bicycle", "dog", "cat", "bucket", "gas_cylinder", "leopard", "atm", "fan"}
    out: list[dict] = []
    refined: dict[str, str] = {}
    light, prev_who, prev_set, prev_base = "night", None, None, None
    for k, s in enumerate(sc):
        text = _text(s); who = s.get("who"); mood = s.get("mood", "serious")
        # --- set: the scene's own setting, refined by place words, kept for the rest of the story
        base = SET_OF_SETTING.get(s.get("setting"), "oldroom")
        st = first(text, [(n, p) for n, p in SET_WORDS if not (n == "bus_inside" and base == "road" and False)])
        if st and (st != base):
            if st in ("road", "station", "haveli", "forest", "corridor") and s.get("setting") in ("oldroom", "desk", "corridor"):
                st = None                                         # a place word for the story world, not for this room
        if base != prev_base:
            refined.pop(base, None)
        if st:
            refined[base] = st
        st = refined.get(base, base); prev_base = base
        light = (first(text, LIGHT_WORDS) or light) if k else (first(text, LIGHT_WORDS) or "night")
        if st in ("hospital", "classroom", "office", "shop", "lobby") and light == "night" and not has(text, "रात|night"):
            light = "dusk"
        # --- who is on screen
        names = []
        for i in ids:
            c = cast[i]
            keys = [i.lower(), str(c.get("name") or "").lower(), str(c.get("name_en") or "").lower()]
            if any(x and x in text for x in keys):
                names.append(i)
        cur = [who] if who in cast else []
        for i in names:
            if i not in cur: cur.append(i)
        if who in cast and prev_set == st:
            for i in out[-1]["_ids"] if out else []:
                if i not in cur and i in cast and len(cur) < 2: cur.append(i)
        if not cur and ids:
            cur = [ids[0]]
        cur = cur[:3]
        extras = []
        if has(text, GHOST_WORDS) and not has(text, "भूत नहीं|नहीं भूत"): extras.append("ghost")
        elif has(text, SHADOW_WORDS): extras.append("shadow")
        else:
            look = first(text, EXTRA_WORDS)
            have = {cast[i].get("look") for i in cur if i in cast}
            if look and who not in cast and (look not in have or len(cur) < 1) and not names:
                extras.append(f"extra_{look}")
        acts = []
        used = set()
        for i in cur:
            x = slot.get(i, .5); used.add(x)
            acts.append({"id": i, "x": x, "flip": x > .5, "scale": .9 if x == .5 and len(cur) > 1 else 1.0, "dy": -12 if x == .5 and len(cur) > 1 else 0})
        for e in extras[:1]:
            if len(acts) >= 3: break
            x = .84 if .84 not in used else .16
            acts.append({"id": e, "x": x, "flip": x > .5, "scale": 1.05, "dy": 0})
        # --- poses and faces
        subject = who if who in cast else (names[0] if names else (cur[0] if cur else None))
        pose = first(text, POSE_WORDS) or ("shock" if mood == "surprised" else "stand")
        props = found(text, PROP_WORDS)
        if pose == "stand" and any(p in HOLDS for p in props):
            pose = "hold"
        face = ("scared" if has(text, FEAR_WORDS) else "angry" if has(text, ANGRY_WORDS) else "sad" if has(text, SAD_WORDS) else
                "happy" if has(text, HAPPY_WORDS) else "sly" if has(text, SLY_WORDS) else
                {"serious": "serious", "curious": "neutral", "surprised": "surprised", "happy": "happy", "wry": "sly", "neutral": "neutral"}.get(mood, "serious"))
        if k == len(sc) - 1 and face in ("serious", "neutral", "surprised"): face = "scared"
        for a in acts:
            if a["id"].startswith("extra_"):
                a["look"] = a["id"][6:]; a["pose"] = "stand"; a["face"] = "serious"
            elif a["id"] in ("ghost", "shadow"):
                a["look"] = a["id"]; a["pose"] = "stand"; a["face"] = "serious"
            elif a["id"] == subject:
                a["pose"], a["face"] = pose, face
            else:
                a["pose"] = "shock" if (mood == "surprised" or has(text, FEAR_WORDS)) and pose != "shock" else "stand"
                a["face"] = "scared" if a["pose"] == "shock" else ("neutral" if mood in ("curious", "neutral") else "serious")
        # --- props
        place_names = {st: SET_WORDS}                                # never repeat a set as a prop
        props = [p for p in props if p in PROPS][:2]
        if st == "bus_inside": props = [p for p in props if p != "bus"]
        alone = len(acts) <= 1
        side = .70 if (not acts or all(a["x"] < .5 for a in acts)) else .30
        pl = []
        for n, p in enumerate(props):
            ground = p in ground_props
            x = side if n == 0 else (1 - side if alone else .5)
            if p in ("bus", "car", "ambulance", "police_jeep"): x = .62 if side > .5 else .38
            y = .648 if ground else (.50 if n == 0 else .56)
            if p in ("bus", "car", "ambulance", "police_jeep"): y = .60        # parked further back, so a person stands in front of it
            anim = {"bus": "enter_right", "car": "enter_left", "ambulance": "enter_left", "police_jeep": "enter_right", "phone": "glow", "lantern": "swing", "bell": "swing", "clock": "pulse",
                    "intercom": "pulse", "mirror": "glow", "candle": "glow", "door": "shake" if pose == "knock" else "none", "key": "drop", "ticket": "drop", "letter": "drop", "note": "drop",
                    "photo": "rise", "doll": "rise", "cctv_screen": "glow", "handprint": "fade_in", "footprints": "fade_in", "chalk_mark": "fade_in", "effigy": "fade_in", "snake": "rise"}.get(p, "fade_in")
            pl.append({"name": p, "x": x, "y": y, "scale": 1.0, "anim": anim})
        # --- the clue close-up
        insert = None
        clue = [p for p in props if p in INSERTABLE]
        if clue and k > 0 and (s.get("shot") == "close" or mood == "surprised" or has(text, CUE)) and not (out and out[-1]["insert"]) and not (out and len(out) > 1 and out[-2]["insert"]):
            insert = clue[0]
        # --- camera
        speaker_on = who in cast
        order = [c for c in ("push", "pull", "pan_right", "pan_left", "still") if c != (out[-1]["cam"] if out else None)]
        cam = order[k % len(order)]
        if s.get("shot") == "close" and speaker_on: cam = "close"
        if has(text, JUMP_WORDS) and mood == "surprised": cam = "shake"
        if k == 0: cam = "push"
        if out and cam == out[-1]["cam"]: cam = order[(k + 1) % len(order)]
        # --- effects
        fx = [f for f, p in FX_WORDS if has(text, p)]
        if "lightning" in fx and "rain" not in fx and has(story, "बारिश|rain"): fx.append("rain")
        if has(story, "बारिश|rain") and st in ("road", "forest", "station", "haveli", "rooftop", "village_lane", "highway", "riverbank", "courtyard") and "rain" not in fx: fx.append("rain")
        if st in ("forest", "road", "riverbank", "well", "village_lane", "station", "rooftop", "haveli", "highway") and light in ("night", "dark"): fx.append("fog")
        if st in ("oldroom", "haveli", "corridor", "stairs", "cctv_room") and "dust" not in fx: fx.append("dust")
        if st == "forest" and light == "night" and "fireflies" not in fx and "rain" not in fx: fx.append("fireflies")
        if mood == "surprised" and "heartbeat" not in fx: fx.append("heartbeat")
        if "speed_lines" in fx and pose != "run" and not has(text, "भाग|दौड़|run|ran|chase|पीछा"): fx.remove("speed_lines")
        if st in ("hospital", "office", "classroom", "shop", "lobby", "kitchen", "bedroom", "bus_inside", "car_inside", "lift", "cctv_room", "desk") and "rain" in fx: fx.remove("rain")
        if light == "day" and "fog" in fx: fx.remove("fog")
        fx = list(dict.fromkeys(fx))
        pri = ["rain", "lightning", "flicker", "fog", "speed_lines", "smoke", "heartbeat", "dust", "fireflies"]
        fx = sorted(fx, key=pri.index)[:3]
        # --- how the scene begins
        tr = None
        if k:
            p = out[-1]
            if has(text, TIME_WORDS) or p["light"] != light: tr = "dip"
            elif pose == "run" and p["set"] != st: tr = "whip"
            elif k == len(sc) - 1 or (mood == "surprised" and has(text, JUMP_WORDS)): tr = "dip" if k == len(sc) - 1 else "cut"
            if tr == "dip" and out[-1].get("trans") == "dip": tr = "cut"
        out.append({"set": st, "light": light, "cam": cam, "fx": fx, "actors": [{k_: v for k_, v in a.items()} for a in acts], "props": pl,
                    "insert": insert, "trans": tr, "_ids": [a["id"] for a in acts if a["id"] in cast]})
        prev_who, prev_set = who, st
    return out


def _sig(b: dict) -> tuple:
    return (b["set"], b["cam"], b["insert"], tuple(p["name"] for p in b["props"]), tuple((a["id"], a["pose"], a["face"]) for a in b["actors"]))


def _vary(boards: list[dict], script: dict) -> None:
    """Never the same composition twice in a row: change the camera, then the pose, then the props."""
    for k in range(1, len(boards)):
        a, b = boards[k - 1], boards[k]
        tries = 0
        while _sig(a) == _sig(b) and tries < 4:
            cycle = [c for c in ("push", "pull", "pan_left", "pan_right", "still") if c != a["cam"] and c != b["cam"]]
            if tries == 0: b["cam"] = cycle[0]
            elif tries == 1 and b["actors"]: b["actors"][0]["pose"] = "peek" if b["actors"][0]["pose"] == "stand" else "stand"
            elif tries == 2 and b["actors"]: b["actors"][-1]["face"] = "scared" if b["actors"][-1]["face"] != "scared" else "serious"
            else: b["cam"] = "pull" if b["cam"] != "pull" else "push"
            tries += 1


def board(script: dict) -> list[dict]:
    n = len(script.get("scenes") or [])
    try:
        inferred = infer(script)
    except Exception:
        inferred = [{} for _ in range(n)]
    for b in inferred:
        b.pop("_ids", None)
    hand = visuals().get(script.get("title")) or visuals().get(script.get("title_en")) or []
    if not (isinstance(hand, list) and len(hand) == n):
        hand = [None] * n
    res = []
    for k in range(n):
        base = sanitize(inferred[k], script, k)
        h = hand[k] if isinstance(hand[k], dict) else None
        own = script["scenes"][k].get("visual")
        for src in (h, own):
            if isinstance(src, dict):
                try:
                    base = _merge(base, src, script, k)
                except Exception:
                    pass
        res.append(base)
    try:
        _vary(res, script)
    except Exception:
        pass
    return res


def _merge(base: dict, src: dict, script: dict, k: int) -> dict:
    """The hand-written board wins; whatever it leaves out comes from inference."""
    s = sanitize(src, script, k)
    out = dict(base)
    for key in ("set", "light", "cam", "trans"):
        if src.get(key) in (SETS if key == "set" else LIGHTS if key == "light" else CAMS if key == "cam" else TRANS):
            out[key] = src[key]
    if "fx" in src and isinstance(src["fx"], (list, tuple)):
        out["fx"] = s["fx"]
    if "actors" in src and isinstance(src["actors"], list):
        by = {a["id"]: a for a in base["actors"]}
        cast = script.get("cast") or {}
        acts = []
        for raw, a in zip([x for x in src["actors"] if isinstance(x, dict) and x.get("id")], s["actors"]):
            d = by.get(a["id"], {})
            m = {**d, **{kk: vv for kk, vv in a.items() if kk in raw or kk == "id"}}
            if "x" not in raw:
                ids = list(cast)
                m["x"] = d.get("x", SLOTS[ids.index(a["id"])] if a["id"] in ids[:3] else .5)
            if "flip" not in raw:
                m["flip"] = m["x"] > .5
            for need, dv in (("pose", "stand"), ("face", "neutral"), ("scale", 1.0), ("dy", 0)):
                m.setdefault(need, dv)
            acts.append(m)
        out["actors"] = acts
    if "props" in src and isinstance(src["props"], list):
        out["props"] = s["props"]
    if "insert" in src:
        out["insert"] = s["insert"]
    if out["insert"]:
        out["actors"] = []
    return out
