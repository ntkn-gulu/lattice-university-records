"""Template helpers: icons, navigation, permission checks for display.

These only decide what the page SHOWS. Every action is still checked on the
server by the route itself; hiding a link is never the security control.
"""
import re
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

from flask import Flask, g, request
from markupsafe import Markup

from .policy import ROLE_LABELS, Role

ICON_DIR = Path(__file__).parent / "static" / "icons"
VIETNAM_TIME = timezone(timedelta(hours=7), "ICT")
ICON_NAME_RE = re.compile(r"^[a-z0-9-]+$")

NAV = [
    # (endpoint, label, icon, permission or None, show only to these roles or None)
    ("home.index",             "Home",      "layout-grid",    None,           None),
    ("students.my_record",     "My record", "graduation-cap", "profile.read", {Role.STUDENT}),
    ("courses.list_courses",   "Courses",   "book-open",      "course.read",  None),
    ("students.list_students", "Students",  "users",          "profile.read", {Role.REGISTRAR, Role.LECTURER}),
    ("audit.audit_log",        "Audit",     "scroll-text",    "audit.read",   None),
    ("audit.access_policy",    "Policy",    "scale",          "policy.read",  None),
    ("admin.list_users",       "Users",     "user",           "user.read",    None),
]


@lru_cache(maxsize=64)
def _icon_markup(name: str) -> str:
    if not ICON_NAME_RE.match(name):
        raise ValueError(f"bad icon name {name}")
    text = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()
    # Drop size and class only on the <svg> tag itself (inner <rect> keeps its width/height).
    svg_tag_end = text.index(">") + 1
    svg_tag = re.sub(r'\s(width|height|class)="[^"]*"', "", text[:svg_tag_end])
    svg_tag = svg_tag.replace("<svg", '<svg class="icon ICONCLASS" aria-hidden="true" focusable="false"', 1)
    return svg_tag + text[svg_tag_end:]


def icon(name: str, extra_class: str = "") -> Markup:
    # Static files from our own repo, never user input.
    return Markup(_icon_markup(name).replace("ICONCLASS", extra_class))


def can(permission: str) -> bool:
    user = g.get("user")
    return bool(user and permission in user.grants)


def nav_items() -> list[dict]:
    user = g.get("user")
    if user is None:
        return []
    items = []
    for endpoint, label, icon_name, permission, roles in NAV:
        if permission and not can(permission):
            continue
        if roles and not roles & set(user.roles):
            continue
        items.append({"endpoint": endpoint, "label": label, "icon": icon_name,
                      "active": request.endpoint == endpoint})
    return items


def initials(name: str) -> str:
    words = [w for w in (name or "").replace("Dr.", "").split() if w]
    if not words:
        return "?"
    return (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper()


def role_labels(roles) -> list[str]:
    return [ROLE_LABELS[r] for r in roles]


def now_label() -> str:
    """Server time for the page margin, e.g. '10 Nov 2026 · 15:42 ICT'."""
    return datetime.now(VIETNAM_TIME).strftime("%d %b %Y · %H:%M ICT")


def two_dp(value) -> str:
    """Two decimals, rounding half up (8.625 -> 8.63), same as the page script."""
    return str(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def register_ui(app: Flask) -> None:
    app.jinja_env.globals.update(icon=icon, can=can, nav_items=nav_items, initials=initials,
                                 role_labels=role_labels, now_label=now_label)
    app.jinja_env.filters["two_dp"] = two_dp
