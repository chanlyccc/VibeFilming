"""Resolve the same Ark account and endpoint for director and media requests."""
import os

DEFAULT_BASE = "https://ark.cn-beijing.volces.com/api/v3"
KEY_ALIASES = ("ARK_API_KEY", "VIBEFILMING_ARK_API_KEY", "ARK_KEY", "ARK_APIKEY", "VOLC_ARK_API_KEY")


def env_first(names):
    return next((os.environ[name].strip() for name in names if os.environ.get(name, "").strip()), "")


def api_key(ark):
    value = str(env_first(KEY_ALIASES) or ark.get("api_key") or "").strip()
    return "" if value == "ark-XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX" else value


def api_base(ark):
    value = env_first(("ARK_API_BASE", "VIBEFILMING_ARK_API_BASE")) or ark.get("api_base") or DEFAULT_BASE
    return str(value).strip().strip("`'\"").rstrip("/")
