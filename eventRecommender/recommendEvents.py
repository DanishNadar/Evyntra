from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from shared.database.dbUtils import connect_existing_db, ensure_parent_dir, read_text_file, require_file


priority_terms = {
    "applied ai": 2.0,
    "ai engineering": 2.0,
    "agent": 1.8,
    "agents": 1.8,
    "llm": 1.7,
    "machine learning": 1.6,
    "ml systems": 1.8,
    "data": 1.2,
    "workflow": 1.2,
    "infrastructure": 1.5,
    "robotics": 1.7,
    "computer vision": 1.7,
    "autonomous": 1.6,
    "software": 1.2,
    "industry": 1.1,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rank online events for AI engineering learning goals.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--preferences", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--modelPath", default="")
    parser.add_argument("--limit", type=int, default=25)
    return parser.parse_args()


def json_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def load_events(db_path: str) -> list[dict]:
    connection = connect_existing_db(db_path)
    migrate_recommendation_columns(connection)
    rows = connection.execute(
        """
        SELECT * FROM events
        WHERE isOnline = 1
        ORDER BY eventDate, eventTitle
        """
    ).fetchall()
    connection.close()
    return [dict(row) for row in rows]


def migrate_recommendation_columns(connection) -> None:
    existing = {row["name"] for row in connection.execute("PRAGMA table_info(events)").fetchall()}
    columns = {
        "recommendationSummary": "TEXT",
        "matchScore": "REAL",
        "calendarStatus": "TEXT DEFAULT 'notAdded'",
        "calendarAddedAt": "TEXT",
        "calendarEventId": "TEXT",
        "calendarIcsPath": "TEXT",
    }
    for column_name, column_type in columns.items():
        if column_name not in existing:
            connection.execute(f"ALTER TABLE events ADD COLUMN {column_name} {column_type}")
    connection.execute("CREATE INDEX IF NOT EXISTS idxEventsRecommendationStatus ON events (recommendationStatus)")
    connection.execute("CREATE INDEX IF NOT EXISTS idxEventsMatchScore ON events (matchScore)")
    connection.commit()


def save_recommendations(db_path: str, ranked_items: list[tuple[float, str, dict]]) -> None:
    connection = connect_existing_db(db_path)
    migrate_recommendation_columns(connection)
    for score, summary, event in ranked_items:
        connection.execute(
            """
            UPDATE events
            SET recommendationStatus = ?,
                recommendationSummary = ?,
                matchScore = ?
            WHERE eventTitle = ?
            """,
            ("recommended", summary, round(score, 1), event.get("eventTitle", "")),
        )
    connection.commit()
    connection.close()


def heuristic_score(event: dict, profile: str, preferences: str) -> tuple[float, list[str]]:
    event_text = " ".join(
        str(event.get(key, ""))
        for key in ["eventTitle", "eventDescription", "topicTags", "companyNames", "speakerNames"]
    ).lower()
    preference_words = set(re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{2,}", preferences.lower()))
    profile_words = set(re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{2,}", profile.lower()))

    score = 3.0
    reasons: list[str] = []
    for term, weight in priority_terms.items():
        if term in event_text:
            score += weight
            reasons.append(f"mentions {term}")

    overlap = sorted(word for word in preference_words if len(word) > 3 and word in event_text)
    profile_overlap = sorted(word for word in profile_words if len(word) > 4 and word in event_text)
    score += min(len(overlap) * 0.35, 2.0)
    score += min(len(profile_overlap) * 0.2, 1.0)

    if overlap:
        reasons.append("matches preferences: " + ", ".join(overlap[:6]))
    if profile_overlap:
        reasons.append("connects to profile: " + ", ".join(profile_overlap[:5]))

    return min(score, 10.0), reasons[:5]


def load_llm(model_path: str):
    if not model_path:
        return None
    require_file(model_path, "Model path")
    try:
        from llama_cpp import Llama

        return Llama(model_path=model_path, n_ctx=4096, verbose=False)
    except ImportError:
        raise RuntimeError("llama-cpp-python is not installed. Install it or omit --modelPath to use heuristic ranking.")


def ask_llm(llm, prompt: str) -> str:
    result = llm(prompt, max_tokens=450, temperature=0.35, stop=["</s>"])
    return result["choices"][0]["text"].strip()


def event_summary(event: dict) -> str:
    speakers = ", ".join(json_list(event.get("speakerNames", ""))[:5])
    companies = ", ".join(json_list(event.get("companyNames", ""))[:5])
    return "\n".join(
        [
            f"Title: {event.get('eventTitle', '')}",
            f"URL: {event.get('eventUrl', '')}",
            f"Date: {event.get('eventDate', '')} {event.get('eventStartTime', '')} {event.get('eventTimezone', '')}",
            f"Description: {event.get('eventDescription', '')[:1200]}",
            f"Speakers: {speakers}",
            f"Companies: {companies}",
            f"Tags: {', '.join(json_list(event.get('topicTags', '')))}",
        ]
    )


def build_report(events: list[dict], profile: str, preferences: str, model_path: str, limit: int) -> tuple[str, list[tuple[float, str, dict]]]:
    llm = load_llm(model_path)
    scored = []
    for event in events:
        score, reasons = heuristic_score(event, profile, preferences)
        scored.append((score, reasons, event))

    scored.sort(key=lambda item: item[0], reverse=True)
    lines = ["# Recommended Online AI Events", ""]

    ranked_updates: list[tuple[float, str, dict]] = []

    for rank, (score, reasons, event) in enumerate(scored[:limit], start=1):
        speakers = json_list(event.get("speakerNames", ""))
        companies = json_list(event.get("companyNames", ""))
        tags = [*companies[:3], *speakers[:3]]

        if llm:
            prompt = f"""Profile:\n{profile}\n\nPreferences:\n{preferences}\n\nEvent:\n{event_summary(event)}\n\nWrite a practical recommendation for this event. Include why useful, what to listen for, LinkedIn post angle, tags, and a score from 1 to 10."""
            llm_text = ask_llm(llm, prompt)
            why = llm_text
            listen_for = "See model recommendation above."
            post_angle = "See model recommendation above."
        else:
            why = "This event appears useful because it " + ("; ".join(reasons) if reasons else "is an online AI-related event with learning potential.")
            listen_for = "Listen for concrete architecture choices, implementation tradeoffs, data workflows, deployment lessons, and examples that connect AI capability to business or user impact."
            post_angle = "Reflect on one practical idea from the session and connect it to how aspiring AI Engineers learn to turn models into working systems."

        ranked_updates.append((score, why, event))

        lines.extend(
            [
                f"## {rank}. {event.get('eventTitle', '').strip()}",
                "",
                f"- **Event link:** {event.get('eventUrl', '')}",
                f"- **Date and time:** {event.get('eventDate', '')} {event.get('eventStartTime', '')} {event.get('eventTimezone', '')}".strip(),
                f"- **Why this is useful:** {why}",
                f"- **What to listen for:** {listen_for}",
                f"- **Potential LinkedIn post angle:** {post_angle}",
                f"- **Companies or speakers to tag:** {', '.join(tags) if tags else 'Not visible in scraped data'}",
                f"- **Match score:** {round(score, 1)}/10",
                "",
            ]
        )

    return "\n".join(lines), ranked_updates


def main() -> None:
    args = parse_args()
    profile = read_text_file(args.profile, "Profile file")
    preferences = read_text_file(args.preferences, "Preferences file")
    events = load_events(args.db)
    if not events:
        raise RuntimeError("No online events found in the database.")

    report, ranked_updates = build_report(events, profile, preferences, args.modelPath, args.limit)
    save_recommendations(args.db, ranked_updates)
    out_path = ensure_parent_dir(args.out)
    out_path.write_text(report, encoding="utf-8")
    print(f"Wrote ranked event report to {out_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
