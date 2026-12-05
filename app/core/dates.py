"""Date helpers shared by agents and retrieval."""

import re
from datetime import date, datetime, timedelta, timezone

# «15/07/2026», «15-07-2026», «15.07.2026», «15 tháng 07 năm 2026»
_VN_DATE = re.compile(r"(?<!\d)(\d{1,2})\s*(?:/|-|\.|tháng)\s*(\d{1,2})\s*(?:/|-|\.|năm)\s*(\d{4}|\d{2})(?!\d)")


def parse_vn_date(value: str | date | None) -> date | None:
    """Parse a contract date as written (dd/mm/yyyy, «ngày … tháng … năm …», ISO); None if unreadable."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    m = _VN_DATE.search(text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y + 2000 if y < 100 else y, mo, d)
        except ValueError:
            return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def parse_as_of(as_of: str | date | None) -> date:
    """Analysis date: the given one, or today when missing / unreadable."""
    if as_of is None:
        return date.today()
    return parse_vn_date(as_of) or date.today()


def format_display_dates(value: str) -> str:
    """Vietnamese dates in reader-facing prose; storage and source URLs keep their original values."""
    def replace(match: re.Match) -> str:
        raw = match.group(0)
        try:
            if "T" in raw:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                dt = dt.replace(tzinfo=dt.tzinfo or timezone.utc).astimezone(timezone(timedelta(hours=7)))
                return dt.strftime("%d/%m/%Y, %H:%M")
            return date.fromisoformat(raw).strftime("%d/%m/%Y")
        except ValueError:
            return raw

    pattern = r"\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?\b"
    return "".join(
        part if part.startswith(("http://", "https://")) else re.sub(pattern, replace, part)
        for part in re.split(r'(https?://[^\s<>"\']+)', str(value))
    )
