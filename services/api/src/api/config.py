import os
import sys
from pathlib import Path

from api.languages_generated import BETA_FLAGS, CATALOG_LANGS, LANGS, SPEECHIFY_VOICES

# -------------------------
# Supported / Default Languages
# -------------------------
LOCAL_HTTPS = (
    os.getenv("BABELING_LOCAL_PROD_AUTH") == "1"
    and os.getenv("CORS_ORIGINS") == "https://local.babeling.app"
    and not os.getenv("RAILWAY_ENVIRONMENT_ID")
)
LOCAL_READER_BETA = (
    LOCAL_HTTPS
    and (
        Path(__file__).resolve().parents[4] / "work/japanese-reader/enable-local"
    ).is_file()
)


def _beta_enabled(flag: str) -> bool:
    return os.getenv(f"BABELING_{flag}_BETA") == "1"


# Preserve the public switches and local overrides used by development and tests.
ARABIC_BETA = LOCAL_HTTPS or _beta_enabled("ARABIC")
KOREAN_BETA = LOCAL_READER_BETA or _beta_enabled("KOREAN")
JAPANESE_BETA = LOCAL_READER_BETA or _beta_enabled("JAPANESE")
_pt_root = Path(__file__).resolve().parents[4] / "work/portuguese-reader"
PORTUGUESE_DICTIONARY = _pt_root / "v2/definitions.sqlite"
_local_pt = (
    LOCAL_HTTPS
    and (_pt_root / "enable-local").is_file()
    and PORTUGUESE_DICTIONARY.is_file()
    and (_pt_root / "deps/pt_core_news_sm/meta.json").is_file()
)
if _local_pt:
    # Only the local HTTPS reader needs the checkout-local spaCy wheel.
    sys.path.append(str(_pt_root / "deps"))
PORTUGUESE_BETA = _local_pt or _beta_enabled("PORTUGUESE")
PERSONAL_ONLY = frozenset(LANGS).difference(CATALOG_LANGS)


def language_enabled(code: str) -> bool:
    """Consult the existing local overrides and deployment switches at request time."""
    flag = BETA_FLAGS.get(code)
    if flag is None:
        return code in LANGS
    overrides = {
        "ARABIC": ARABIC_BETA,
        "KOREAN": KOREAN_BETA,
        "JAPANESE": JAPANESE_BETA,
        "PORTUGUESE": PORTUGUESE_BETA,
    }
    if flag in overrides:
        return overrides[flag]
    return _beta_enabled(flag)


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
