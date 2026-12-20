"""StyleSense AI - personal AI fashion stylist (Streamlit)."""
import html as _html
from pathlib import Path

import streamlit as st

from modules import color_recommendations as cr
from modules import fashion_chatbot as fc
from modules import groq_client as gq
from modules import image_analysis as ia
from modules import outfit_generator as og

st.set_page_config(page_title="StyleSense AI", page_icon="✦", layout="wide", initial_sidebar_state="expanded")

PAGES = ["Home", "My Profile", "Skin Tone Analysis", "Color Recommendations", "Outfit Generator",
         "Style Preferences", "Color Combination Explorer", "AI Fashion Assistant"]
esc = _html.escape


def html(s):
    st.markdown(s, unsafe_allow_html=True)


def load_css():
    try:
        css = (Path(__file__).parent / "assets" / "styles.css").read_text(encoding="utf-8")
        html(f"<style>{css}</style>")
    except OSError:
        st.warning("assets/styles.css could not be loaded; using default styling.")


def init_state():
    defaults = {"nav": "Home", "profile": {}, "ai_analysis": None, "manual_undertone": None, "manual_depth": None,
                "palette": None, "outfits": None, "aesthetics": None, "scores": None, "chat": [], "explorer": None}
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def go(page):
    st.session_state.nav = page


def idx(options, value):
    return options.index(value) if value in options else 0


def active_undertone():
    """Manual choice wins over the AI estimate. Returns (undertone, depth)."""
    ai = st.session_state.ai_analysis or {}
    ut = st.session_state.manual_undertone or ai.get("undertone")
    depth = st.session_state.manual_depth or ai.get("depth")
    return ut, depth


def notice(msg):
    if msg:
        st.warning(msg)


# ------------------------------------------------------------------ Home
def page_home():
    html('<div class="hero"><div class="hero-eyebrow">✦ AI PERSONAL STYLIST</div>'
         '<h1>Discover the Colors and Styles That Suit You.</h1>'
         '<p>StyleSense AI is your personal color consultant and fashion stylist. Explore flattering colors, build complete outfits for any '
         'occasion and chat with an AI stylist that remembers your preferences.</p></div>')
    st.button("Get Started", type="primary", on_click=go, args=("My Profile",))
    features = [("🎨", "Skin Tone Analysis", "Estimate your undertone from a photo, or choose it yourself."),
                ("🌈", "Color Recommendations", "Primary, neutral and accent colors with HEX swatches."),
                ("👔", "Outfit Generator", "Complete outfits for your occasion, season and budget."),
                ("✨", "Style Preferences", "Find the fashion aesthetics that match how you like to dress."),
                ("🧭", "Color Explorer", "Pick 2-3 colors and discover what pairs beautifully."),
                ("💬", "AI Fashion Assistant", "Ask anything about colors, combinations and outfits.")]
    html("<h3>Everything you need to dress with confidence</h3><div class='card-grid'>" + "".join(
        f"<div class='feature-card'><div class='icon'>{i}</div><h4>{t}</h4><p>{d}</p></div>" for i, t, d in features) + "</div>")
    steps = [("Tell us about you", "Add a few optional preferences."), ("Find your palette", "Upload a photo or pick an undertone."),
             ("Generate outfits", "Get tailored combinations."), ("Chat and refine", "Ask the stylist for more ideas.")]
    html("<h3>How it works</h3><div class='card-grid'>" + "".join(
        f"<div class='step-card'><span class='step-num'>{n}</span><h4>{t}</h4><p>{d}</p></div>" for n, (t, d) in enumerate(steps, 1)) + "</div>")
    html("<div class='footer'>✦ StyleSense AI · Suggestions are style inspiration, not rules. Photos are never stored.</div>")


# ------------------------------------------------------------------ Profile
def page_profile():
    st.header("My Profile")
    st.caption("Everything here is optional. Your name is never sent to the AI.")
    p = st.session_state.profile
    ages = ["Prefer not to say", "Under 18", "18-24", "25-34", "35-44", "45-54", "55+"]
    cats = ["Prefer not to say", "Men's", "Women's", "Unisex"]
    styles = ["Not sure yet"] + og.STYLES + ["Sporty", "Creative", "Smart Casual"]
    lifestyles = ["Not specified", "Professional", "Casual", "Student", "Business", "Party / Social", "Creative", "Athletic"]
    types = ["Shirts", "T-shirts", "Polos", "Blouses", "Traditional wear", "Dresses", "Trousers", "Jeans", "Skirts", "Jackets", "Blazers", "Sweaters"]
    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Name (optional)", value=p.get("name", ""))
        age = c2.selectbox("Age range (optional)", ages, index=idx(ages, p.get("age")))
        category = c1.selectbox("Clothing category / presentation (optional)", cats, index=idx(cats, p.get("category")))
        style = c2.selectbox("Preferred fashion style", styles, index=idx(styles, p.get("style")))
        lifestyle = c1.selectbox("Lifestyle", lifestyles, index=idx(lifestyles, p.get("lifestyle")))
        clothing = c2.multiselect("Preferred clothing types", types, default=[t for t in p.get("clothing_types", []) if t in types])
        fav = c1.text_input("Favorite colors", value=p.get("favorite_colors", ""), placeholder="e.g. navy, olive, cream")
        dis = c2.text_input("Colors you dislike", value=p.get("disliked_colors", ""), placeholder="e.g. neon yellow")
        saved = st.form_submit_button("Save profile", type="primary")
    if saved:
        st.session_state.profile = {"name": name.strip(), "age": age, "category": category, "style": style, "lifestyle": lifestyle,
                                    "favorite_colors": fav.strip(), "disliked_colors": dis.strip(), "clothing_types": clothing}
        st.success("Profile saved." + (f" Welcome, {name.strip()}!" if name.strip() else ""))
    st.button("Next: Skin Tone Analysis →", on_click=go, args=("Skin Tone Analysis",))


# ------------------------------------------------------------------ Skin tone
def page_skin():
    st.header("Skin Tone Analysis")
    st.info("This is a visual **estimate** for choosing clothing colors. Lighting, camera settings, makeup and filters can change the result, "
            "so please correct it below if it doesn't feel right. No ethnicity, race or other personal attributes are identified, "
            "and your photo is processed in memory only and never saved.")
    up = st.file_uploader("Upload a clear, well-lit face photo (JPG, PNG or WEBP, max 5 MB)", type=["jpg", "jpeg", "png", "webp"])
    if up:
        try:
            img, b64 = ia.prepare_image(up)
        except ValueError as exc:
            st.error(str(exc))
            img = None
        if img:
            st.image(img, width=260, caption="Preview")
            if st.button("Analyze my skin tone", type="primary"):
                with st.spinner("Analyzing..."):
                    try:
                        st.session_state.ai_analysis = ia.analyze_skin_tone(b64)
                    except gq.AIUnavailableError as exc:
                        st.error(str(exc))
                        st.info("No problem: choose your undertone manually below and continue.")
                    except ValueError as exc:
                        st.error(f"{exc} Please try a different photo or choose manually.")
    ai = st.session_state.ai_analysis
    if ai:
        c = st.columns(3)
        for col, (lbl, val) in zip(c, [("Skin depth", ai["depth"]), ("Undertone", ai["undertone"]), ("Confidence", ai["confidence"])]):
            col.markdown(f"<div class='metric-card'><div class='label'>{lbl}</div><div class='value'>{esc(val)}</div></div>", unsafe_allow_html=True)
        if ai["notes"]:
            st.caption(f"Note: {ai['notes']}")
    st.subheader("Manual selection / correction")
    uts, depths = ["Use AI estimate"] + ia.UNDERTONES[:-1], ["Use AI estimate"] + ia.DEPTHS[:-1]
    c1, c2 = st.columns(2)
    ut = c1.selectbox("Undertone", uts, index=idx(uts, st.session_state.manual_undertone))
    dp = c2.selectbox("Skin depth", depths, index=idx(depths, st.session_state.manual_depth))
    st.session_state.manual_undertone = None if ut == uts[0] else ut
    st.session_state.manual_depth = None if dp == depths[0] else dp
    final, depth = active_undertone()
    st.success(f"Using: **{final or 'not set'}** undertone" + (f", {depth} depth" if depth else ""))
    st.button("Next: Color Recommendations →", on_click=go, args=("Color Recommendations",))


# ------------------------------------------------------------------ Colors
def page_colors():
    st.header("Color Recommendations")
    final, depth = active_undertone()
    options = ia.UNDERTONES
    ut = st.selectbox("Undertone to use", options, index=idx(options, final or "Uncertain"))
    if not final:
        st.caption("Tip: run the Skin Tone Analysis first, or just pick an undertone here.")
    if st.button("Generate my palette", type="primary"):
        with st.spinner("Your stylist is mixing colors..."):
            pal, msg = cr.get_color_recommendations(st.session_state.profile, ut, depth)
        st.session_state.palette, st.session_state.palette_msg = pal, msg
    pal = st.session_state.palette
    if not pal:
        return
    notice(st.session_state.get("palette_msg"))
    if pal.get("confidence"):
        st.caption(f"Undertone basis: {pal['undertone_estimate'] or ut} (confidence: {pal['confidence']}). Estimates, not confirmed facts.")
    sections = [("Primary colors", "recommended_colors"), ("Secondary colors", "secondary_colors"), ("Neutrals", "neutral_colors"),
                ("Accent colors", "accent_colors"), ("Colors to use carefully", "colors_to_use_carefully")]
    for title, key in sections:
        if pal.get(key):
            st.subheader(title)
            html(cr.swatch_html(pal[key]))
            with st.expander("Why these work"):
                for c in pal[key]:
                    st.markdown(f"**{c['name']}** `{c['hex']}`: {c['reason']}")
    if pal.get("combinations"):
        st.subheader("Combinations that work")
        for c in pal["combinations"]:
            if c["hexes"]:
                html(cr.swatch_html([{"name": n, "hex": h} for n, h in zip(c["colors"] or c["hexes"], c["hexes"])]))
            st.write(c["why"])
    with st.expander("Palette overview chart"):
        st.pyplot(cr.palette_figure(pal))
    if pal.get("styling_tips"):
        st.subheader("Styling tips")
        for t in pal["styling_tips"]:
            st.markdown(f"- {t}")
    st.button("Next: Outfit Generator →", on_click=go, args=("Outfit Generator",))


# ------------------------------------------------------------------ Outfits
def page_outfits():
    st.header("Outfit Generator")
    prof = st.session_state.profile
    c1, c2, c3 = st.columns(3)
    occasion = c1.selectbox("Occasion", og.OCCASIONS)
    season = c2.selectbox("Season", og.SEASONS)
    cat_idx = idx(og.CATEGORIES, prof.get("category"))
    category = c3.selectbox("Clothing category", og.CATEGORIES, index=cat_idx)
    budget = c1.selectbox("Budget", og.BUDGETS, index=1)
    style = c2.selectbox("Preferred style", og.STYLES, index=idx(og.STYLES, prof.get("style")))
    if not st.session_state.palette:
        st.caption("Tip: generate a palette first for outfits matched to your colors.")
    if st.button("Generate outfits", type="primary"):
        opts = {"occasion": occasion, "season": season, "category": category, "budget": budget, "style": style}
        with st.spinner("Styling your outfits..."):
            res, msg = og.generate_outfits(prof, opts, st.session_state.palette, active_undertone()[0])
        st.session_state.outfits, st.session_state.outfits_msg = res, msg
    res = st.session_state.outfits
    if res:
        notice(st.session_state.get("outfits_msg"))
        for o in res["outfits"]:
            html(og.outfit_html(o))
        for t in res["styling_tips"]:
            st.markdown(f"- {t}")


# ------------------------------------------------------------------ Style prefs
def page_style():
    st.header("Style Preferences")
    st.caption("A short, optional quiz about how you like to dress. These are style preferences, not a personality reading.")
    with st.form("style_form"):
        answers = [st.radio(q, list(opts), index=None, key=f"q{i}") for i, (q, opts) in enumerate(og.QUESTIONS)]
        liked = st.multiselect("Which aesthetics do you enjoy?", list(og.AESTHETICS))
        sent = st.form_submit_button("Find my aesthetics", type="primary")
    if sent:
        if any(a is None for a in answers) and not liked:
            st.warning("Answer at least one question or pick an aesthetic.")
        else:
            scores = og.score_aesthetics(answers, liked)
            st.session_state.scores = scores
            st.session_state.aesthetics = [a for a, s in scores[:3] if s > 0]
    scores = st.session_state.scores
    if scores:
        top = max(s for _, s in scores) or 1
        st.subheader("Your style leanings")
        for a, s in scores[:5]:
            html(f"<div class='bar-row'><div class='bar-label'><b>{a}</b><span>{og.AESTHETICS[a]}</span></div>"
                 f"<div class='bar'><div style='width:{int(100 * s / top)}%'></div></div></div>")
        st.success("Saved: your top aesthetics will guide the AI assistant.")


# ------------------------------------------------------------------ Explorer
def page_explorer():
    st.header("Color Combination Explorer")
    n = st.radio("How many colors?", [2, 3], horizontal=True)
    defaults = ["#1F3A5F", "#C19A6B", "#F5F5DC"]
    cols = st.columns(n)
    hexes = [col.color_picker(f"Color {i + 1}", defaults[i]).upper() for i, col in enumerate(cols)]
    html(cr.swatch_html([{"name": f"Color {i + 1}", "hex": h} for i, h in enumerate(hexes)]))
    if st.button("Explore combinations", type="primary"):
        with st.spinner("Analyzing harmony..."):
            st.session_state.explorer = cr.explore_combination(hexes, active_undertone()[0]) + (hexes,)
    ex = st.session_state.explorer
    if not ex:
        return
    data, msg, used = ex
    notice(msg)
    st.subheader(f"Harmony: {data['harmony_type'] or 'Overview'}")
    st.write(data["explanation"])
    maths = cr.harmony_math(used)
    st.markdown("**Color-wheel relatives**")
    for label, hx in maths.items():
        html(f"<b>{label}</b>" + cr.swatch_html([{"name": h, "hex": h} for h in hx]))
    if data["complementary_suggestions"]:
        st.subheader("Complementary suggestions")
        html(cr.swatch_html(data["complementary_suggestions"]))
    for title, key in [("Shirts", "shirts"), ("Trousers", "trousers"), ("Shoes", "shoes"), ("Accessories", "accessories")]:
        if data["pieces"].get(key):
            st.subheader(title)
            html(cr.swatch_html(data["pieces"][key]))
    if data["alternatives"]:
        st.subheader("Alternative combinations")
        for a in data["alternatives"]:
            html(cr.swatch_html([{"name": h, "hex": h} for h in a["colors"]]))
            st.write(a["note"])


# ------------------------------------------------------------------ Assistant
QUICK = ["Which shirt color goes with black trousers?", "What should I wear to a wedding?", "Suggest a professional office outfit.",
         "How can I style a navy blue shirt?", "Suggest a summer outfit."]


def queue(text):
    st.session_state.queued = text


def page_chat():
    st.header("AI Fashion Assistant")
    st.caption("I use your saved profile, undertone, palette and outfits as context.")
    cols = st.columns(len(QUICK))
    for col, q in zip(cols, QUICK):
        col.button(q, on_click=queue, args=(q,), key=f"quick_{q}", width="stretch")
    for m in st.session_state.chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
    prompt = st.chat_input("Ask your stylist anything...") or st.session_state.pop("queued", None)
    if prompt:
        history = list(st.session_state.chat)
        st.session_state.chat.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                ctx = fc.build_context({"profile": st.session_state.profile, "undertone": active_undertone()[0], "palette": st.session_state.palette,
                                        "outfits": st.session_state.outfits, "aesthetics": st.session_state.aesthetics})
                try:
                    answer = fc.reply(history, prompt, ctx)
                except gq.AIUnavailableError as exc:
                    answer = f"⚠️ {exc}"
            st.markdown(answer)
        st.session_state.chat.append({"role": "assistant", "content": answer})
    if st.session_state.chat:
        st.button("Clear conversation", on_click=lambda: st.session_state.update(chat=[]))


# ------------------------------------------------------------------ Main
def main():
    init_state()
    load_css()
    with st.sidebar:
        html("<div class='logo'>✦ Style<span>Sense</span> AI</div>")
        st.radio("Navigate", PAGES, key="nav", label_visibility="collapsed")
        st.divider()
        if gq.has_api_key():
            st.caption("🟢 AI connected")
        else:
            st.caption("🟠 No Groq API key found: offline sample mode. See README.")
    {"Home": page_home, "My Profile": page_profile, "Skin Tone Analysis": page_skin, "Color Recommendations": page_colors,
     "Outfit Generator": page_outfits, "Style Preferences": page_style, "Color Combination Explorer": page_explorer,
     "AI Fashion Assistant": page_chat}[st.session_state.nav]()


main()
