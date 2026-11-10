"""Load settings from the environment (.env in the repo root).

The app refuses to start when a required secret is missing, so it can
never run with a default or empty password.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

REQUIRED_VARS = ("LATTICE_SECRET_KEY", "URS_APP_PASSWORD")


class ConfigError(RuntimeError):
    """Raised when a required setting is missing."""


def load_config() -> dict:
    missing = [name for name in REQUIRED_VARS if not os.environ.get(name)]
    if missing:
        raise ConfigError("Missing required settings: " + ", ".join(missing))

    cookie_secure = os.environ.get("LATTICE_COOKIE_SECURE", "0") == "1"
    return {
        "DEMO_MODE": os.environ.get("LATTICE_DEMO_MODE", "0") == "1",   # list demo usernames on /login
        "SECRET_KEY": os.environ["LATTICE_SECRET_KEY"],
        "DB_CONNINFO": {                                   # the app always logs in as urs_app
            "host":     os.environ.get("DB_HOST", "127.0.0.1"),
            "port":     int(os.environ.get("DB_PORT", "5433")),
            "dbname":   os.environ.get("DB_NAME", "lattice"),
            "user":     "urs_app",
            "password": os.environ["URS_APP_PASSWORD"],
        },
        "DEBUG": False,                                    # never show debug pages
        "PROPAGATE_EXCEPTIONS": False,                     # errors go to our safe handler
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Strict",
        "SESSION_COOKIE_SECURE": cookie_secure,
        "MAX_CONTENT_LENGTH": 64 * 1024,                   # small forms only
    }
