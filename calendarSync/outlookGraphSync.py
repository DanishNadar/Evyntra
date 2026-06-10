from __future__ import annotations

import os
from pathlib import Path

from calendarSync.createIcsFile import CalendarEvent


def load_env(path: str = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def missing_graph_credentials() -> list[str]:
    required = ["MS_GRAPH_CLIENT_ID", "MS_GRAPH_TENANT_ID"]
    return [key for key in required if not os.getenv(key)]


def graph_setup_message(missing: list[str] | None = None) -> str:
    missing_text = f" Missing: {', '.join(missing)}." if missing else ""
    return (
        "Microsoft Graph sync needs OAuth credentials in .env."
        f"{missing_text} Add MS_GRAPH_CLIENT_ID and MS_GRAPH_TENANT_ID, install msal and requests, "
        "then rerun with --mode graph. For the simple Outlook path, use --mode ics and import the .ics file."
    )


def event_to_graph_payload(event: CalendarEvent) -> dict:
    return {
        "subject": event.calendar_title,
        "body": {
            "contentType": "Text",
            "content": event.description,
        },
        "start": {
            "dateTime": event.start_datetime.replace(tzinfo=None).isoformat(timespec="seconds"),
            "timeZone": event.timezone_id,
        },
        "end": {
            "dateTime": event.end_datetime.replace(tzinfo=None).isoformat(timespec="seconds"),
            "timeZone": event.timezone_id,
        },
        "location": {
            "displayName": event.location,
        },
        "isOnlineMeeting": False,
    }


def sync_events_to_outlook(events: list[CalendarEvent], dry_run: bool = False) -> list[str]:
    load_env()
    missing = missing_graph_credentials()
    if missing:
        raise RuntimeError(graph_setup_message(missing))

    try:
        import msal
        import requests
    except ImportError:
        raise RuntimeError(
            "Microsoft Graph sync requires optional packages: python -m pip install msal requests. "
            "You can use --mode ics without these packages."
        )

    client_id = os.environ["MS_GRAPH_CLIENT_ID"]
    tenant_id = os.environ["MS_GRAPH_TENANT_ID"]
    authority = f"https://login.microsoftonline.com/{tenant_id}"
    scopes = ["Calendars.ReadWrite"]
    app = msal.PublicClientApplication(client_id=client_id, authority=authority)
    flow = app.initiate_device_flow(scopes=scopes)
    if "user_code" not in flow:
        raise RuntimeError("Could not start Microsoft device login flow.")

    print(flow["message"])
    token = app.acquire_token_by_device_flow(flow)
    if "access_token" not in token:
        raise RuntimeError(f"Microsoft Graph OAuth failed: {token.get('error_description', token)}")

    if dry_run:
        return ["dryRunGraphEvent" for _ in events]

    headers = {"Authorization": f"Bearer {token['access_token']}", "Content-Type": "application/json"}
    created_ids: list[str] = []
    for event in events:
        response = requests.post(
            "https://graph.microsoft.com/v1.0/me/events",
            headers=headers,
            json=event_to_graph_payload(event),
            timeout=30,
        )
        if response.status_code >= 300:
            raise RuntimeError(f"Graph event creation failed for {event.event_title}: {response.status_code} {response.text}")
        created_ids.append(response.json().get("id", ""))
    return created_ids
