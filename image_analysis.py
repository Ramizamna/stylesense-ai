"""Image validation and AI skin-tone / undertone estimation."""
import base64
import io

from PIL import Image, ImageOps

from . import groq_client as gq

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_BYTES = 5 * 1024 * 1024
UNDERTONES = ["Warm", "Cool", "Neutral", "Olive", "Uncertain"]
DEPTHS = ["Very Fair", "Fair", "Light", "Medium", "Tan", "Deep", "Very Deep", "Uncertain"]

ANALYSIS_PROMPT = """Look at the visible skin appearance in this photo for clothing-color purposes only.
Estimate (1) approximate skin-tone depth and (2) possible undertone.
Rules: do NOT identify or guess ethnicity, race, age, gender, identity or any sensitive attribute.
If there is no clear face/skin or the lighting is poor, answer "Uncertain" with Low confidence.
Return ONLY JSON:
{"skin_tone_depth": "one of Very Fair, Fair, Light, Medium, Tan, Deep, Very Deep, Uncertain",
 "undertone_estimate": "one of Warm, Cool, Neutral, Olive, Uncertain",
 "confidence": "Low, Medium or High",
 "notes": "one or two sentences on lighting/filters/makeup that may affect accuracy"}"""


def prepare_image(uploaded_file):
    """Validate the upload and return (PIL image, base64 JPEG). Nothing is written to disk."""
    data = uploaded_file.getvalue()
    if len(data) > MAX_BYTES:
        raise ValueError("The image is larger than 5 MB. Please upload a smaller photo.")
    try:
        Image.open(io.BytesIO(data)).verify()
        img = Image.open(io.BytesIO(data))
    except Exception:
        raise ValueError("That file could not be read as an image.")
    if img.format not in ALLOWED_FORMATS:
        raise ValueError("Unsupported format. Please upload a JPG, PNG or WEBP image.")
    img = ImageOps.exif_transpose(img).convert("RGB")  # re-encoding also strips metadata
    img.thumbnail((1024, 1024))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return img, base64.b64encode(buf.getvalue()).decode("utf-8")


def _validate(data):
    def pick(value, allowed):
        value = str(value or "").strip().title()
        return value if value in allowed else "Uncertain"

    conf = str(data.get("confidence", "Low")).strip().title()
    return {
        "depth": pick(data.get("skin_tone_depth"), DEPTHS),
        "undertone": pick(data.get("undertone_estimate"), UNDERTONES),
        "confidence": conf if conf in ("Low", "Medium", "High") else "Low",
        "notes": str(data.get("notes", ""))[:400],
    }


def analyze_skin_tone(image_b64):
    """Send the image to the Groq vision model and return a validated dict."""
    messages = [
        {"role": "system", "content": gq.STYLIST_SYSTEM_PROMPT},
        {"role": "user", "content": [
            {"type": "text", "text": ANALYSIS_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
        ]},
    ]
    return gq.run_json_task(messages, gq.VISION_MODEL, _validate, temperature=0.2, max_tokens=800)
