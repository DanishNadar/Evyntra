from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


timezone_aliases = {
    "UTC": "UTC",
    "GMT": "UTC",
    "EST": "America/New_York",
    "EDT": "America/New_York",
    "CST": "America/Chicago",
    "CDT": "America/Chicago",
    "MST": "America/Denver",
    "MDT": "America/Denver",
    "PST": "America/Los_Angeles",
    "PDT": "America/Los_Angeles",
}


@dataclass
class CalendarEvent:
    event_title: str
    event_url: str
    event_date: str
    event_start_time: str
    event_end_time: str
    event_timezone: str
    event_description: str
    host_names: list[str]
    speaker_names: list[str]
    company_names: list[str]
    recommendation_summary: str
    source_platform: str
    start_datetime: datetime
    end_datetime: datetime
    timezone_id: str

    @property
    def calendar_title(self) -> str:
        return f"[AI Event] {self.event_title}"

    @property
    def location(self) -> str:
        return self.event_url

    @property
    def description(self) -> str:
        return "\n".join(
            [
                f"Event: {self.event_title}",
                "",
                "Why this may be useful:",
                self.recommendation_summary or "No recommendation notes available.",
                "",
                "Hosts:",
                ", ".join(self.host_names) if self.host_names else "Not available",
                "",
                "Speakers:",
                ", ".join(self.speaker_names) if self.speaker_names else "Not available",
                "",
                "Companies:",
                ", ".join(self.company_names) if self.company_names else "Not available",
                "",
                "LinkedIn Event:",
                self.event_url,
                "",
                "Source:",
                self.source_platform or "linkedin",
                "",
                self.event_description,
            ]
        ).strip()


def json_list(value: str | None) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
        return [str(item) for item in parsed] if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def parse_bool(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def clean_date(value: str) -> str:
    return re.sub(r"\b(mon|tue|wed|thu|fri|sat|sun)(day)?\b,?", "", value, flags=re.IGNORECASE).strip(" ,")


def parse_event_date(value: str) -> datetime:
    cleaned = clean_date(value)
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", cleaned, flags=re.IGNORECASE)
    formats = [
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m/%d/%y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%b %d %Y",
        "%d %B %Y",
        "%d %b %Y",
    ]
    for date_format in formats:
        try:
            return datetime.strptime(cleaned, date_format)
        except ValueError:
            continue
    raise ValueError(f"Could not parse eventDate: {value}")


def parse_event_time(value: str) -> tuple[int, int]:
    cleaned = value.strip().upper().replace(".", "")
    cleaned = re.sub(r"\s+", " ", cleaned)
    formats = ["%I:%M %p", "%I %p", "%H:%M", "%H"]
    for time_format in formats:
        try:
            parsed = datetime.strptime(cleaned, time_format)
            return parsed.hour, parsed.minute
        except ValueError:
            continue
    raise ValueError(f"Could not parse eventStartTime: {value}")


def timezone_id(value: str) -> str:
    cleaned = (value or "America/Chicago").strip()
    return timezone_aliases.get(cleaned.upper(), cleaned)


def calendar_event_from_row(row: dict) -> CalendarEvent:
    date_part = parse_event_date(str(row.get("eventDate") or ""))
    start_hour, start_minute = parse_event_time(str(row.get("eventStartTime") or ""))
    tz_id = timezone_id(str(row.get("eventTimezone") or "America/Chicago"))

    try:
        tz = ZoneInfo(tz_id)
    except Exception:
        tz_id = "America/Chicago"
        tz = ZoneInfo(tz_id)

    start_datetime = date_part.replace(hour=start_hour, minute=start_minute, tzinfo=tz)
    end_time = str(row.get("eventEndTime") or "").strip()
    if end_time:
        end_hour, end_minute = parse_event_time(end_time)
        end_datetime = date_part.replace(hour=end_hour, minute=end_minute, tzinfo=tz)
        if end_datetime <= start_datetime:
            end_datetime += timedelta(days=1)
    else:
        end_datetime = start_datetime + timedelta(hours=1)

    return CalendarEvent(
        event_title=str(row.get("eventTitle") or ""),
        event_url=str(row.get("eventUrl") or ""),
        event_date=str(row.get("eventDate") or ""),
        event_start_time=str(row.get("eventStartTime") or ""),
        event_end_time=str(row.get("eventEndTime") or ""),
        event_timezone=str(row.get("eventTimezone") or ""),
        event_description=str(row.get("eventDescription") or ""),
        host_names=json_list(row.get("hostNames")),
        speaker_names=json_list(row.get("speakerNames")),
        company_names=json_list(row.get("companyNames")),
        recommendation_summary=str(row.get("recommendationSummary") or ""),
        source_platform=str(row.get("sourcePlatform") or "linkedin"),
        start_datetime=start_datetime,
        end_datetime=end_datetime,
        timezone_id=tz_id,
    )


def escape_ics_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def fold_ics_line(line: str) -> str:
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line

    pieces = []
    current = ""
    for char in line:
        if len((current + char).encode("utf-8")) > 75:
            pieces.append(current)
            current = f" {char}"
        else:
            current += char
    if current:
        pieces.append(current)
    return "\r\n".join(pieces)


def format_dt(value: datetime) -> str:
    return value.strftime("%Y%m%dT%H%M%S")


def build_ics(events: list[CalendarEvent]) -> str:
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AI Event Pipeline//LinkedIn Events//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]

    for event in events:
        uid_source = f"{event.event_title}-{event.event_url}".encode("utf-8").hex()[:48]
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid_source}@ai-event-pipeline",
                f"DTSTAMP:{now}",
                f"DTSTART;TZID={event.timezone_id}:{format_dt(event.start_datetime)}",
                f"DTEND;TZID={event.timezone_id}:{format_dt(event.end_datetime)}",
                f"SUMMARY:{escape_ics_text(event.calendar_title)}",
                f"LOCATION:{escape_ics_text(event.location)}",
                f"URL:{escape_ics_text(event.event_url)}",
                f"DESCRIPTION:{escape_ics_text(event.description)}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(fold_ics_line(line) for line in lines) + "\r\n"


def write_ics_file(events: list[CalendarEvent], out_path: str) -> Path:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_ics(events), encoding="utf-8", newline="")
    return path
