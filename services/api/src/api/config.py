import os
from pathlib import Path

# -------------------------
# Supported / Default Languages
# -------------------------
LOCAL_HTTPS = (
    os.getenv("BABELING_LOCAL_PROD_AUTH") == "1"
    and os.getenv("CORS_ORIGINS") == "https://local.babeling.app"
    and not os.getenv("RAILWAY_ENVIRONMENT_ID")
)
ARABIC_BETA = LOCAL_HTTPS or os.getenv("BABELING_ARABIC_BETA") == "1"
LANGS = {
    "ar": "Modern Standard Arabic",
    "en": "English",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
    "de": "German"
}
FRENCH_DIALOGUE = os.getenv("BABELING_FRENCH_DIALOGUE") == "1"
DEFAULT_SRC_LANG = "en"
DEFAULT_TGT_LANG = "fr"

# -------------------------
# Paths / URLs
# -------------------------
# -- Gemini translate / annotate prompts
PROMPTS_DIR = Path(os.environ.get("BABELING_PROMPTS_DIR"))

# Use the deployed worker by default. Local inference is opt-in for testing.
ALIGN_BACKEND = os.environ.get("BABELING_ALIGN_BACKEND", "modal")
if ALIGN_BACKEND not in ("local", "modal"):
    raise ValueError("BABELING_ALIGN_BACKEND must be 'local' or 'modal'")

# -------------------------
# Pronounce
# -------------------------
SPEECHIFY_API_KEY = os.environ.get("SPEECHIFY_API_KEY")
SPEECHIFY_VOICES = {
    "ar": ("ar-AE", "aseel"),
    "en": ("en-US", "geffen_32"),
    "fr": ("fr-FR", "isabelle-agent"),
    "es": ("es-ES", "vega"),
    "it": ("it-IT", "benedetta-agent"),
    "de": ("de-DE", "henrik-agent"),
}
