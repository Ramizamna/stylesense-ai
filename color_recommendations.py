"""Color recommendations, swatch rendering, palette charts and the combination explorer."""
import colorsys
import html
import json
import re

from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch

from . import groq_client as gq

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# ---- Offline fallback palettes (used ONLY when the AI is unavailable) ----
_FALLBACK = {
    "Warm": dict(
        rec=[("Terracotta", "#E2725B"), ("Olive Green", "#708238"), ("Mustard", "#E1AD01"), ("Warm Teal", "#2A7F7F"), ("Rust", "#B7410E")],
        neu=[("Cream", "#FFFDD0"), ("Camel", "#C19A6B"), ("Chocolate Brown", "#4A2C1A"), ("Khaki", "#BDB76B")],
        acc=[("Coral", "#FF7F50"), ("Antique Gold", "#D4AF37"), ("Peach", "#FFCBA4")],
        avoid=[("Icy Blue", "#BFE3F5"), ("Stark White", "#FFFFFF"), ("Cool Fuchsia", "#C71585")]),
    "Cool": dict(
        rec=[("Navy Blue", "#000080"), ("Emerald Green", "#50C878"), ("Burgundy", "#800020"), ("Royal Blue", "#4169E1"), ("Plum", "#673147")],
        neu=[("Charcoal", "#36454F"), ("Soft White", "#F8F8FF"), ("Slate Gray", "#708090"), ("Cool Taupe", "#8B8589")],
        acc=[("Lavender", "#B57EDC"), ("Raspberry", "#E30B5C"), ("Icy Pink", "#F4C2D7")],
        avoid=[("Orange", "#FF8C00"), ("Mustard", "#E1AD01"), ("Golden Yellow", "#FFC72C")]),
    "Neutral": dict(
        rec=[("Dusty Teal", "#5F9EA0"), ("Soft Rose", "#C08081"), ("Sage", "#9CAF88"), ("Denim Blue", "#4F6D8F"), ("Mauve", "#915F6D")],
        neu=[("Ivory", "#FFFFF0"), ("Greige", "#B8B0A2"), ("Charcoal", "#36454F"), ("Stone", "#A8A08D")],
        acc=[("Berry", "#8E2C5B"), ("Soft Gold", "#CDAA5C"), ("Periwinkle", "#8F9FE6")],
        avoid=[("Neon Green", "#39FF14"), ("Neon Yellow", "#E6F000"), ("Harsh Orange", "#FF6600")]),
    "Olive": dict(
        rec=[("Moss Green", "#8A9A5B"), ("Deep Teal", "#006D6F"), ("Burnt Orange", "#CC5500"), ("Aubergine", "#580F41"), ("Warm Red", "#B22222")],
        neu=[("Cream", "#FFFDD0"), ("Khaki", "#C3B091"), ("Espresso", "#3B2417"), ("Stone", "#A8A08D")],
        acc=[("Gold", "#D4AF37"), ("Turquoise", "#30D5C8"), ("Saffron", "#F4C430")],
        avoid=[("Washed-out Lilac", "#D8BFD8"), ("Pale Pink", "#F8C8DC"), ("Silvery Gray", "#C0C0C0")]),
}


def _items(pairs, why):
    return [{"name": n, "hex": h, "reason": why} for n, h in pairs]


def fallback_palette(undertone):
    f = _FALLBACK.get(undertone, _FALLBACK["Neutral"])
    rec, neu = _items(f["rec"], "Harmonizes with this undertone."), _items(f["neu"], "A versatile base that balances brighter pieces.")
    return {
        "undertone_estimate": undertone if undertone in _FALLBACK else "Neutral",
        "confidence": "Low",
        "recommended_colors": rec,
        "secondary_colors": rec[2:] or rec,
        "neutral_colors": neu,
        "accent_colors": _items(f["acc"], "Use in small doses (scarf, tie, bag)."),
        "colors_to_use_carefully": _items(f["avoid"], "May feel less harmonious near the face; works better lower down."),
        "combinations": [
            {"colors": [rec[i]["name"], neu[i % len(neu)]["name"]], "hexes": [rec[i]["hex"], neu[i % len(neu)]["hex"]],
             "why": "A saturated color grounded by a calm neutral."} for i in range(3)],
        "styling_tips": ["Treat these as starting points, not rules.", "Check colors in natural daylight.", "Pair one statement color with two neutrals."],
    }


# ---- Validation helpers ----
def clean_colors(items, limit=8):
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        name, hx = str(it.get("name", "")).strip()[:40], str(it.get("hex", "")).strip()
        hx = hx if hx.startswith("#") else "#" + hx
        if name and HEX_RE.match(hx):
            out.append({"name": name, "hex": hx.upper(), "reason": str(it.get("reason", "")).strip()[:300]})
    return out[:limit]


def _validate_palette(d):
    keys = {"recommended_colors": "recommended_colors", "secondary_colors": "secondary_colors", "neutral_colors": "neutral_colors",
            "accent_colors": "accent_colors", "colors_to_use_carefully": "colors_to_use_carefully"}
    out = {k: clean_colors(d.get(k)) for k in keys}
    if not out["recommended_colors"] or not out["neutral_colors"]:
        raise ValueError("The AI response was missing required colors.")
    combos = []
    for c in d.get("combinations") or []:
        if isinstance(c, dict):
            hexes = [h for h in (str(x).upper() for x in c.get("hexes", [])) if HEX_RE.match(h)]
            combos.append({"colors": [str(x)[:40] for x in c.get("colors", [])][:3], "hexes": hexes[:3], "why": str(c.get("why", ""))[:400]})
    out["combinations"] = combos[:6]
    out["styling_tips"] = [str(t)[:300] for t in (d.get("styling_tips") or [])][:8]
    out["undertone_estimate"] = str(d.get("undertone_estimate", ""))[:30]
    out["confidence"] = str(d.get("confidence", ""))[:20]
    return out


def profile_to_text(profile):
    """Summarise the profile for prompts. The user's name is intentionally not sent."""
    skip = {"Prefer not to say", "Not specified", "Not sure yet", ""}
    labels = [("age", "Age range"), ("category", "Clothing category"), ("style", "Preferred style"), ("lifestyle", "Lifestyle"),
              ("favorite_colors", "Favorite colors"), ("disliked_colors", "Disliked colors"), ("clothing_types", "Preferred clothing")]
    parts = []
    for key, label in labels:
        v = profile.get(key)
        v = ", ".join(v) if isinstance(v, list) else v
        if v and v not in skip:
            parts.append(f"{label}: {v}")
    return "; ".join(parts) or "No profile details provided."


def get_color_recommendations(profile, undertone, depth):
    """Return (palette dict, notice). Falls back to offline data if the AI fails."""
    prompt = f"""Create a personalized clothing color palette.
Undertone (estimated or user-selected, not a confirmed fact): {undertone}. Skin depth: {depth or 'unknown'}.
User profile: {profile_to_text(profile)}
Respect favorite/disliked colors. Give 4-6 colors for recommended_colors, 3-4 secondary_colors, 4 neutral_colors, 3 accent_colors,
3 colors_to_use_carefully (gently phrased, not "bad"), 3 combinations and 4 styling_tips.
Return ONLY JSON:
{{"undertone_estimate":"","confidence":"","recommended_colors":[{{"name":"","hex":"#RRGGBB","reason":""}}],
"secondary_colors":[],"neutral_colors":[],"accent_colors":[],"colors_to_use_carefully":[],
"combinations":[{{"colors":["name","name"],"hexes":["#RRGGBB","#RRGGBB"],"why":""}}],"styling_tips":[""]}}"""
    msgs = [{"role": "system", "content": gq.STYLIST_SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
    try:
        return gq.run_json_task(msgs, gq.TEXT_MODEL, _validate_palette), None
    except (gq.AIUnavailableError, ValueError) as exc:
        return fallback_palette(undertone), f"AI unavailable ({exc}) Showing offline sample recommendations instead."


# ---- Rendering helpers ----
def text_color(hx):
    r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
    return "#2B2B2B" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#FFFFFF"


def swatch_html(colors):
    """HTML swatch grid. Names are escaped; HEX values are validated before reaching here."""
    cards = "".join(
        f'<div class="swatch"><div class="swatch-color" style="background:{c["hex"]}"></div>'
        f'<div class="swatch-name">{html.escape(c["name"])}</div><div class="swatch-hex">{c["hex"]}</div></div>'
        for c in colors)
    return f'<div class="swatch-grid">{cards}</div>'


def palette_figure(palette):
    """Matplotlib overview of the full palette, grouped by category."""
    rows = [("Primary", palette["recommended_colors"]), ("Neutrals", palette["neutral_colors"]), ("Accents", palette["accent_colors"])]
    rows = [(t, c) for t, c in rows if c]
    fig = Figure(figsize=(8, 1.3 * len(rows)), facecolor="#FAF6EF")
    ax = fig.subplots()
    ax.set_xlim(0, 8)
    ax.set_ylim(0, len(rows))
    ax.axis("off")
    for r, (title, colors) in enumerate(rows):
        y = len(rows) - r - 1
        ax.text(0, y + 0.5, title, va="center", fontsize=10, color="#2B2B2B")
        for i, c in enumerate(colors[:6]):
            ax.add_patch(FancyBboxPatch((1.3 + i * 1.1, y + 0.15), 1.0, 0.7, boxstyle="round,pad=0.02", fc=c["hex"], ec="#D9C9B0"))
            ax.text(1.8 + i * 1.1, y + 0.05, c["hex"], ha="center", va="top", fontsize=6, color="#555")
    fig.tight_layout()
    return fig


# ---- Color Combination Explorer ----
def _shift(hx, degrees):
    r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + degrees / 360) % 1, l, s)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def harmony_math(hexes):
    """Computed color-wheel relationships (complementary, analogous, triadic)."""
    return {
        "Complementary": [_shift(h, 180) for h in hexes],
        "Analogous": [_shift(h, d) for h in hexes[:1] for d in (-30, 30)],
        "Triadic": [_shift(h, d) for h in hexes[:1] for d in (120, 240)],
    }


def _validate_explorer(d):
    pieces = {k: clean_colors((d.get("pieces") or {}).get(k), 4) for k in ("shirts", "trousers", "shoes", "accessories")}
    if not str(d.get("explanation", "")).strip() or not any(pieces.values()):
        raise ValueError("The AI response was incomplete.")
    alts = []
    for a in d.get("alternatives") or []:
        if isinstance(a, dict):
            hexes = [h for h in (str(x).upper() for x in a.get("colors", [])) if HEX_RE.match(h)]
            if hexes:
                alts.append({"colors": hexes[:3], "note": str(a.get("note", ""))[:300]})
    return {"harmony_type": str(d.get("harmony_type", ""))[:60], "explanation": str(d["explanation"])[:900],
            "complementary_suggestions": clean_colors(d.get("complementary_suggestions"), 4), "pieces": pieces, "alternatives": alts[:4]}


def explore_combination(hexes, undertone=None):
    """Return (analysis dict, notice) for 2-3 chosen colors."""
    prompt = f"""The user picked these clothing colors: {', '.join(hexes)}. Undertone (optional context): {undertone or 'unknown'}.
Explain the color harmony, suggest complementary colors, and recommend matching shirts, trousers, shoes and accessories, plus 3 alternative combinations.
Return ONLY JSON:
{{"harmony_type":"","explanation":"","complementary_suggestions":[{{"name":"","hex":"#RRGGBB","reason":""}}],
"pieces":{{"shirts":[{{"name":"","hex":"#RRGGBB","reason":""}}],"trousers":[],"shoes":[],"accessories":[]}},
"alternatives":[{{"colors":["#RRGGBB","#RRGGBB"],"note":""}}]}}"""
    msgs = [{"role": "system", "content": gq.STYLIST_SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
    try:
        return gq.run_json_task(msgs, gq.TEXT_MODEL, _validate_explorer), None
    except (gq.AIUnavailableError, ValueError) as exc:
        comp = [{"name": f"Complement of {h}", "hex": c, "reason": "Opposite on the color wheel."} for h, c in zip(hexes, harmony_math(hexes)["Complementary"])]
        base = fallback_palette("Neutral")
        pieces = {"shirts": base["recommended_colors"][:3], "trousers": base["neutral_colors"][:3], "shoes": base["neutral_colors"][2:4], "accessories": base["accent_colors"][:3]}
        return ({"harmony_type": "Color-wheel based", "explanation": "Offline suggestion computed from the color wheel; pair saturated colors with calm neutrals.",
                 "complementary_suggestions": comp[:3], "pieces": pieces,
                 "alternatives": [{"colors": harmony_math(hexes)["Analogous"], "note": "Analogous shades for a softer look."}]},
                f"AI unavailable ({exc}) Showing offline suggestions instead.")
