"""Conversational AI stylist that uses the user's saved context."""
from . import color_recommendations as cr
from . import groq_client as gq

CHAT_RULES = """You are chatting with a user inside the StyleSense AI app. Keep answers concise, friendly and practical
(short paragraphs or brief lists). Mention HEX codes when you name colors. If their question lacks key details (occasion, season),
give a useful answer first and then ask one short follow-up. Use the saved context below when relevant, but do not repeat it back."""


def build_context(state):
    """Collect profile, undertone, palette, outfits and aesthetics from session state."""
    lines = [f"Profile: {cr.profile_to_text(state.get('profile', {}))}"]
    if state.get("undertone"):
        lines.append(f"Undertone (estimate/selected, not confirmed): {state['undertone']}")
    pal = state.get("palette")
    if pal:
        names = [f"{c['name']} {c['hex']}" for c in pal["recommended_colors"][:5] + pal["neutral_colors"][:3]]
        lines.append("Recommended palette: " + ", ".join(names))
    outfits = state.get("outfits")
    if outfits:
        lines.append("Recently generated outfits: " + "; ".join(
            f"{o['title']} ({o['top']['color']} {o['top']['item']} + {o['bottom']['color']} {o['bottom']['item']})" for o in outfits["outfits"][:4]))
    if state.get("aesthetics"):
        lines.append("Top style preferences: " + ", ".join(state["aesthetics"]))
    return "\n".join(lines)


def reply(history, user_message, context):
    """Return the assistant's reply text. Raises AIUnavailableError on failure."""
    messages = [{"role": "system", "content": f"{gq.STYLIST_SYSTEM_PROMPT}\n\n{CHAT_RULES}\n\nSaved context:\n{context}"}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history[-10:]]
    messages.append({"role": "user", "content": user_message})
    text = gq.complete(messages, gq.TEXT_MODEL, temperature=0.7, max_tokens=1200)
    if not text:
        raise gq.AIUnavailableError("The AI returned an empty answer. Please try again.")
    return text
