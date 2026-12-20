"""AI outfit engine and the local style-preference questionnaire scoring."""
import html

from . import color_recommendations as cr
from . import groq_client as gq

OCCASIONS = ["Office", "Wedding", "Casual", "University", "Party", "Dinner", "Interview"]
SEASONS = ["Summer", "Winter", "Spring", "Autumn"]
CATEGORIES = ["Men's", "Women's", "Unisex"]
BUDGETS = ["Low", "Medium", "Premium"]
STYLES = ["Minimalist", "Classic", "Streetwear", "Formal", "Casual", "Elegant", "Traditional"]


def _piece(p):
    if not isinstance(p, dict):
        return None
    item = str(p.get("item") or p.get("name") or "").strip()[:60]
    color = str(p.get("color") or "").strip()[:40]
    hx = str(p.get("hex", "")).strip()
    hx = hx if hx.startswith("#") else "#" + hx
    if not (item and color):
        return None
    return {"item": item, "color": color, "hex": hx.upper() if cr.HEX_RE.match(hx) else "#BDBDBD"}


def _validate(data):
    outfits = []
    for o in data.get("outfits") or []:
        if not isinstance(o, dict):
            continue
        top, bottom, shoes = _piece(o.get("top")), _piece(o.get("bottom")), _piece(o.get("shoes"))
        if not (top and bottom and shoes):
            continue
        outfits.append({
            "title": str(o.get("title", "Outfit"))[:80], "top": top, "bottom": bottom, "shoes": shoes,
            "outerwear": _piece(o.get("outerwear")),
            "accessories": [str(a)[:80] for a in (o.get("accessories") or [])][:5],
            "explanation": str(o.get("explanation", ""))[:600],
            "alternatives": [str(a)[:120] for a in (o.get("alternatives") or [])][:4],
        })
    if len(outfits) < 5:
        raise ValueError("The AI returned fewer than five complete outfits.")
    return {"outfits": outfits, "styling_tips": [str(t)[:300] for t in (data.get("styling_tips") or [])][:6]}


def _fallback(palette, opts):
    pal = palette or cr.fallback_palette("Neutral")
    prim, neu, acc = pal["recommended_colors"], pal["neutral_colors"], pal["accent_colors"] or pal["recommended_colors"]
    top_name, bottom_name = ("Blouse", "Trousers") if opts["category"] == "Women's" else ("Shirt", "Chinos")
    cold = opts["season"] in ("Winter", "Autumn")
    outfits = []
    for i in range(5):
        t, b, s, a = prim[i % len(prim)], neu[i % len(neu)], neu[(i + 1) % len(neu)], acc[i % len(acc)]
        coat = neu[(i + 2) % len(neu)]
        outfits.append({
            "title": f"{opts['style']} {opts['occasion']} look {i + 1}",
            "top": {"item": top_name, "color": t["name"], "hex": t["hex"]},
            "bottom": {"item": bottom_name, "color": b["name"], "hex": b["hex"]},
            "shoes": {"item": "Shoes", "color": s["name"], "hex": s["hex"]},
            "outerwear": {"item": "Coat" if opts["season"] == "Winter" else "Jacket", "color": coat["name"], "hex": coat["hex"]} if cold else None,
            "accessories": [f"{a['name']} scarf or pocket square", "Classic watch", "Leather belt"],
            "explanation": f"{t['name']} brings color while {b['name']} keeps the look balanced.",
            "alternatives": [f"Swap the {top_name.lower()} for {prim[(i + 1) % len(prim)]['name']}"],
        })
    return {"outfits": outfits, "styling_tips": ["Offline sample outfits: connect the AI for tailored results."]}


def generate_outfits(profile, opts, palette, undertone):
    """Return (result dict, notice). Uses the saved palette as context when available."""
    pal_txt = ", ".join(f"{c['name']} {c['hex']}" for c in (palette or {}).get("recommended_colors", [])[:6]
                        + (palette or {}).get("neutral_colors", [])[:4]) or "none yet"
    prompt = f"""Create 6 complete, realistic outfit combinations.
Occasion: {opts['occasion']}; Season: {opts['season']}; Category: {opts['category']}; Budget: {opts['budget']}; Style: {opts['style']}.
Undertone (estimate/selected): {undertone or 'unknown'}. Preferred palette: {pal_txt}.
User profile: {cr.profile_to_text(profile)}
Each outfit needs top, bottom (trouser or skirt), shoes, accessories, optional outerwear (null if not needed), a short explanation and alternative color options.
Return ONLY JSON:
{{"outfits":[{{"title":"","top":{{"item":"","color":"","hex":"#RRGGBB"}},"bottom":{{"item":"","color":"","hex":"#RRGGBB"}},
"shoes":{{"item":"","color":"","hex":"#RRGGBB"}},"outerwear":null,"accessories":[""],"explanation":"","alternatives":[""]}}],"styling_tips":[""]}}"""
    msgs = [{"role": "system", "content": gq.STYLIST_SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
    try:
        return gq.run_json_task(msgs, gq.TEXT_MODEL, _validate, max_tokens=4000), None
    except (gq.AIUnavailableError, ValueError) as exc:
        return _fallback(palette, opts), f"AI unavailable ({exc}) Showing offline sample outfits instead."


def outfit_html(o):
    """Render one outfit card. All AI text is HTML-escaped."""
    e = html.escape
    pieces = [("Top", o["top"]), ("Bottom", o["bottom"]), ("Shoes", o["shoes"])]
    if o.get("outerwear"):
        pieces.append(("Outerwear", o["outerwear"]))
    chips = "".join(
        f'<div class="piece"><span class="dot" style="background:{p["hex"]}"></span><div><div class="piece-label">{lbl}</div>'
        f'<div class="piece-name">{e(p["color"])} {e(p["item"])}</div><div class="swatch-hex">{p["hex"]}</div></div></div>'
        for lbl, p in pieces)
    acc = ", ".join(e(a) for a in o["accessories"]) or "—"
    alts = "".join(f"<li>{e(a)}</li>" for a in o["alternatives"])
    return (f'<div class="outfit-card"><h4>{e(o["title"])}</h4><div class="pieces">{chips}</div>'
            f'<p><b>Accessories:</b> {acc}</p><p>{e(o["explanation"])}</p>'
            f'{"<p><b>Alternatives</b></p><ul>" + alts + "</ul>" if alts else ""}</div>')


# ---- Style-preference questionnaire (rule-based scoring of stated preferences) ----
AESTHETICS = {
    "Minimalist": "Clean lines, quiet colors and few details.",
    "Classic": "Timeless pieces that never go out of season.",
    "Elegant": "Refined fabrics and polished silhouettes.",
    "Sporty": "Comfort-led, athletic-inspired and easy to move in.",
    "Streetwear": "Relaxed fits, graphics and trend-aware layering.",
    "Creative": "Expressive color, pattern and unexpected mixes.",
    "Traditional": "Cultural and heritage clothing with craft and detail.",
    "Smart Casual": "Relaxed but put-together, between formal and casual.",
}

QUESTIONS = [
    ("How do you prefer to dress?", {
        "Comfort first": {"Sporty": 2, "Streetwear": 1, "Minimalist": 1},
        "Polished and put-together": {"Classic": 2, "Elegant": 2, "Smart Casual": 1},
        "I like to express myself": {"Creative": 2, "Streetwear": 2},
        "Keep it simple": {"Minimalist": 3}}),
    ("Simple or bold outfits?", {
        "Simple and muted": {"Minimalist": 2, "Classic": 1},
        "A balance of both": {"Smart Casual": 2, "Elegant": 1},
        "Bold and eye-catching": {"Creative": 2, "Streetwear": 2}}),
    ("Traditional or modern clothing?", {
        "Mostly traditional": {"Traditional": 3, "Elegant": 1},
        "A mix of both": {"Smart Casual": 1, "Traditional": 1, "Classic": 1},
        "Mostly modern": {"Streetwear": 1, "Minimalist": 1, "Creative": 1}}),
    ("Comfortable or structured clothing?", {
        "Comfortable and relaxed": {"Sporty": 2, "Streetwear": 1, "Smart Casual": 1},
        "A mix of both": {"Smart Casual": 2},
        "Structured and tailored": {"Classic": 2, "Elegant": 2}}),
]


def score_aesthetics(answers, liked):
    """answers: list of chosen options (one per question); liked: aesthetics the user enjoys."""
    scores = {a: 0 for a in AESTHETICS}
    for (_, options), choice in zip(QUESTIONS, answers):
        for aesthetic, pts in options.get(choice, {}).items():
            scores[aesthetic] += pts
    for a in liked:
        if a in scores:
            scores[a] += 2
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
