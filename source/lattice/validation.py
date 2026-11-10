"""Server-side input validation.

Every value from a form, JSON body or URL is checked here before it is used.
A bad value raises ValidationError, which becomes a 400 response; the
transaction is rolled back, so nothing changes.
The database CHECK constraints repeat the most important rules.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .policy import Role

USERNAME_RE       = re.compile(r"^[a-z0-9._-]{3,32}$")
STUDENT_NUMBER_RE = re.compile(r"^[0-9]{3}H[0-9]{4}$")
COURSE_CODE_RE    = re.compile(r"^[A-Z]{2,5}[0-9]{3}$")
EMAIL_RE          = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,}$")
PHONE_RE          = re.compile(r"^[0-9+() -]{6,20}$")
EVENT_RE          = re.compile(r"^[A-Z_]{3,40}$")
SCORE_RE          = re.compile(r"^[0-9]{1,2}(\.[0-9]{1,2})?$")
CONTROL_CHARS_RE  = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

STUDENT_STATUSES = ("active", "suspended", "graduated")
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256


class ValidationError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(f"{field}: {message}")
        self.field = field
        self.message = message


def clean_text(value, field: str, max_length: int, required: bool = True) -> str | None:
    text = (value if isinstance(value, str) else "").strip()
    if not text:
        if required:
            raise ValidationError(field, "This field is required.")
        return None
    if len(text) > max_length:
        raise ValidationError(field, f"Use at most {max_length} characters.")
    if CONTROL_CHARS_RE.search(text):
        raise ValidationError(field, "This field contains characters that are not allowed.")
    return text


def clean_pattern(value, field: str, pattern: re.Pattern, hint: str, required: bool = True,
                  lower: bool = False, upper: bool = False) -> str | None:
    text = clean_text(value, field, 200, required)
    if text is None:
        return None
    if lower:
        text = text.lower()
    if upper:
        text = text.upper()
    if not pattern.match(text):
        raise ValidationError(field, hint)
    return text


def clean_username(value, field: str = "username") -> str:
    return clean_pattern(value, field, USERNAME_RE,
                         "Use 3–32 characters: a–z, 0–9, dot, dash or underscore.", lower=True)


def clean_student_number(value, field: str = "student_number") -> str:
    return clean_pattern(value, field, STUDENT_NUMBER_RE, "Use the format 523H0101.", upper=True)


def clean_course_code(value, field: str = "course_code") -> str:
    return clean_pattern(value, field, COURSE_CODE_RE, "Use the format IS101.", upper=True)


def clean_email(value, field: str = "email", required: bool = False) -> str | None:
    return clean_pattern(value, field, EMAIL_RE, "Enter a valid email address.", required, lower=True)


def clean_phone(value, field: str = "phone", required: bool = False) -> str | None:
    return clean_pattern(value, field, PHONE_RE, "Use 6–20 digits, spaces, +, ( ) or -.", required)


def clean_status(value, field: str = "status") -> str:
    text = clean_text(value, field, 20)
    if text not in STUDENT_STATUSES:
        raise ValidationError(field, "Choose active, suspended or graduated.")
    return text


def clean_role(value, field: str = "role") -> Role:
    try:
        return Role(clean_text(value, field, 20))
    except ValueError:
        raise ValidationError(field, "Unknown role.") from None


def clean_date(value, field: str = "date_of_birth", required: bool = False) -> date | None:
    text = clean_text(value, field, 10, required)
    if text is None:
        return None
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise ValidationError(field, "Use the format YYYY-MM-DD.") from None
    if not date(1950, 1, 1) <= parsed <= date(2015, 12, 31):
        raise ValidationError(field, "Enter a date between 1950 and 2015.")
    return parsed


def clean_password(value, field: str = "password") -> str:
    text = value if isinstance(value, str) else ""
    if not MIN_PASSWORD_LENGTH <= len(text) <= MAX_PASSWORD_LENGTH:
        raise ValidationError(field, f"Use {MIN_PASSWORD_LENGTH}–{MAX_PASSWORD_LENGTH} characters.")
    return text


def parse_score(value, field: str = "score") -> Decimal:
    """A grade: a plain number from 0 to 10 with at most two decimals.
    Only the allowed shape is accepted (no "1e1", "NaN", "+5", spaces inside)."""
    text = str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""
    if not SCORE_RE.match(text):
        raise ValidationError(field, "Enter a number from 0 to 10, with at most two decimals.")
    try:
        score = Decimal(text)
    except InvalidOperation:
        raise ValidationError(field, "Enter a number from 0 to 10.") from None
    if not Decimal(0) <= score <= Decimal(10):
        raise ValidationError(field, "Enter a number from 0 to 10.")
    return score.quantize(Decimal("0.01"))


def parse_int(value, field: str, minimum: int, maximum: int, default: int | None = None) -> int | None:
    if value in (None, ""):
        return default
    try:
        number = int(str(value))
    except ValueError:
        raise ValidationError(field, "Enter a whole number.") from None
    if not minimum <= number <= maximum:
        raise ValidationError(field, f"Enter a number from {minimum} to {maximum}.")
    return number


def like_pattern(text: str) -> str:
    """Search text for ILIKE: the user's %, _ and \\ are matched literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
