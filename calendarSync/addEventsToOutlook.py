from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from shared.database.dbUtils import connect_existing_db, ensure_parent_dir
from calendarSync.createIcsFile import CalendarEvent, calendar_event_from_row, parse_bool, write_ics_file
from calendarSync.outlookGraphSync import sync_events_to_outlook


calendar_columns = {
    "recommendationSummary": "TEXT",
    "matchScore": "REAL",
    "calendarStatus": "TEXT DEFAULT 'notAdded'",
    "calendarAddedAt": "TEXT",
    "calendarEventId": "TEXT",
    "calendarIcsPath": "TEXT",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export or sync recommended LinkedIn events to Outlook.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--mode", choices=["ics", "graph"], default="ics")
    parser.add_argument("--out", default="")
    parser.add_argument("--recommendedOnly", default="false")
    parser.add_argument("--minMatchScore", type=float, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dryRun", default="false")
    return parser.parse_args()


def migrate_calendar_columns(connection: sqlite3.Connection) -> None:
    existing = {row["name"] for row in connection.execute("PRAGMA table_info(events)").fetchall()}
    for column_name, column_type in calendar_columns.items():
        if column_name not in existing:
            connection.execute(f"ALTER TABLE events ADD COLUMN {column_name} {column_type}")
    connection.execute("CREATE INDEX IF NOT EXISTS idxEventsRecommendationStatus ON events (recommendationStatus)")
    connection.execute("CREATE INDEX IF NOT EXISTS idxEventsMatchScore ON events (matchScore)")
    connection.execute("CREATE INDEX IF NOT EXISTS idxEventsCalendarStatus ON events (calendarStatus)")
    connection.commit()


def load_candidate_rows(
    connection: sqlite3.Connection,
    recommended_only: bool,
    min_match_score: float | None,
    limit: int | None,
) -> list[dict]:
    where_parts = ["isOnline = 1", "COALESCE(eventUrl, '') != ''"]
    params: list[object] = []

    if recommended_only:
        where_parts.append(
            "(recommendationStatus IN ('recommended', 'ranked') OR COALESCE(recommendationSummary, '') != '' OR matchScore IS NOT NULL)"
        )
    if min_match_score is not None:
        where_parts.append("COALESCE(matchScore, 0) >= ?")
        params.append(min_match_score)

    sql = f"""
        SELECT *
        FROM events
        WHERE {" AND ".join(where_parts)}
        ORDER BY COALESCE(matchScore, 0) DESC, eventDate, eventStartTime, eventTitle
    """
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)

    rows = connection.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def update_status(
    connection: sqlite3.Connection,
    event_title: str,
    status: str,
    ics_path: str = "",
    graph_event_id: str = "",
) -> None:
    connection.execute(
        """
        UPDATE events
        SET calendarStatus = ?,
            calendarAddedAt = ?,
            calendarIcsPath = COALESCE(NULLIF(?, ''), calendarIcsPath),
            calendarEventId = COALESCE(NULLIF(?, ''), calendarEventId)
        WHERE eventTitle = ?
        """,
        (status, datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"), ics_path, graph_event_id, event_title),
    )


def row_skip_reason(row: dict) -> str | None:
    if not str(row.get("eventDate") or "").strip():
        return "skippedMissingDate"
    if not str(row.get("eventStartTime") or "").strip():
        return "skippedMissingTime"
    if not str(row.get("eventUrl") or "").strip():
        return "failed"
    return None


def build_calendar_events(connection: sqlite3.Connection, rows: list[dict], dry_run: bool) -> list[CalendarEvent]:
    events: list[CalendarEvent] = []
    for row in rows:
        skip_reason = row_skip_reason(row)
        if skip_reason:
            if not dry_run:
                update_status(connection, row["eventTitle"], skip_reason)
            print(f"Skipping {row.get('eventTitle', '')}: {skip_reason}")
            continue
        try:
            events.append(calendar_event_from_row(row))
        except ValueError as exc:
            status = "skippedMissingDate" if "eventDate" in str(exc) else "skippedMissingTime"
            if not dry_run:
                update_status(connection, row["eventTitle"], status)
            print(f"Skipping {row.get('eventTitle', '')}: {exc}")
    return events


def print_dry_run(events: list[CalendarEvent]) -> None:
    if not events:
        print("No calendar events would be created.")
        return
    for index, event in enumerate(events, start=1):
        print(f"{index}. {event.calendar_title}")
        print(f"   When: {event.start_datetime.isoformat()} to {event.end_datetime.isoformat()}")
        print(f"   Link: {event.event_url}")
        print(f"   Source: {event.source_platform}")


def export_ics(connection: sqlite3.Connection, events: list[CalendarEvent], out_path: str, dry_run: bool) -> None:
    if dry_run:
        print_dry_run(events)
        return
    if not out_path:
        raise RuntimeError("--out is required for --mode ics unless --dryRun true is used.")
    if not events:
        raise RuntimeError("No eligible calendar events found for ICS export.")

    path = write_ics_file(events, str(ensure_parent_dir(out_path)))
    for event in events:
        update_status(connection, event.event_title, "exportedIcs", ics_path=str(path))
    connection.commit()
    print(f"Wrote {len(events)} Outlook-compatible calendar events to {path}")


def sync_graph(connection: sqlite3.Connection, events: list[CalendarEvent], dry_run: bool) -> None:
    if dry_run:
        print_dry_run(events)
        return
    if not events:
        raise RuntimeError("No eligible calendar events found for Outlook Graph sync.")

    event_ids = sync_events_to_outlook(events, dry_run=dry_run)
    for event, event_id in zip(events, event_ids):
        update_status(connection, event.event_title, "syncedOutlook", graph_event_id=event_id)
    connection.commit()
    print(f"Synced {len(events)} events to Outlook calendar with Microsoft Graph.")


def main() -> None:
    args = parse_args()
    dry_run = parse_bool(args.dryRun)
    recommended_only = parse_bool(args.recommendedOnly)
    connection = connect_existing_db(args.db)
    try:
        migrate_calendar_columns(connection)
        rows = load_candidate_rows(connection, recommended_only, args.minMatchScore, args.limit)
        events = build_calendar_events(connection, rows, dry_run)

        if args.mode == "ics":
            export_ics(connection, events, args.out, dry_run)
        else:
            sync_graph(connection, events, dry_run)
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
