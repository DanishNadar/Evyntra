from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from shared.database.dbUtils import ensure_parent_dir, init_sqlite_db, read_text_file, require_file


schema_path = Path(__file__).resolve().parent / "postSchema.sql"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write a LinkedIn post from event notes and previous style examples.")
    parser.add_argument("--notes", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--styleDb", required=True)
    parser.add_argument("--modelPath", default="")
    parser.add_argument("--out", required=True)
    return parser.parse_args()


def load_style_posts(style_db: str) -> list[str]:
    if not Path(style_db).exists():
        connection = init_sqlite_db(style_db, str(schema_path))
        connection.close()
        return []
    connection = sqlite3.connect(style_db)
    connection.row_factory = sqlite3.Row
    connection.executescript(schema_path.read_text(encoding="utf-8"))
    rows = connection.execute("SELECT postText FROM posts ORDER BY createdAt DESC LIMIT 12").fetchall()
    connection.close()
    return [row["postText"] for row in rows if row["postText"]]


def load_llm(model_path: str):
    if not model_path:
        return None
    require_file(model_path, "Model path")
    try:
        from llama_cpp import Llama

        return Llama(model_path=model_path, n_ctx=4096, verbose=False)
    except ImportError:
        raise RuntimeError("llama-cpp-python is not installed. Install it or omit --modelPath to use the built-in draft writer.")


def ask_llm(llm, prompt: str) -> str:
    result = llm(prompt, max_tokens=900, temperature=0.55, stop=["</s>"])
    return result["choices"][0]["text"].strip()


def event_title_from_notes(notes: str) -> str:
    first_line = notes.strip().splitlines()[0] if notes.strip() else "Event"
    return first_line.replace(" Notes", "").strip("[] ")


def actual_notes(notes: str) -> str:
    marker = "[Actual notes go below]"
    if marker.lower() in notes.lower():
        pattern = re.compile(re.escape(marker), re.IGNORECASE)
        return pattern.split(notes, maxsplit=1)[1].strip()
    return notes


def extract_tags(notes: str) -> tuple[list[str], list[str]]:
    note_body = actual_notes(notes)
    linked_words = sorted(
        phrase for phrase in set(re.findall(r"\b[A-Z][A-Za-z0-9&.+-]*(?:\s+[A-Z][A-Za-z0-9&.+-]*){1,3}\b", note_body))
        if len(phrase) > 3 and phrase.lower() not in {"the speaker"}
    )
    hashtags = []
    lower = note_body.lower()
    for tag, signal in [
        ("#AIEngineering", "engineering"),
        ("#ArtificialIntelligence", "ai"),
        ("#MachineLearning", "machine learning"),
        ("#AIAgents", "agent"),
        ("#DataScience", "data"),
        ("#Robotics", "robot"),
        ("#ComputerVision", "vision"),
        ("#MLOps", "mlops"),
    ]:
        if signal in lower:
            hashtags.append(tag)
    return linked_words[:10], hashtags[:6] or ["#AI", "#AIEngineering", "#LearningInPublic"]


def built_in_post(profile: str, notes: str, style_posts: list[str]) -> str:
    title = event_title_from_notes(notes)
    tag_suggestions, hashtags = extract_tags(notes)
    note_body = actual_notes(notes)
    meaningful_lines = [
        line.strip("-• ")
        for line in note_body.splitlines()
        if len(line.strip()) > 45
    ][:5]
    main_point = meaningful_lines[0] if meaningful_lines else "The session gave me a clearer view of how AI moves from interesting demos into real systems."
    second_point = meaningful_lines[1] if len(meaningful_lines) > 1 else "The part that stood out most was the connection between technical choices, user needs, and practical deployment constraints."

    openings = [
        f"**The most useful AI events make the gap between learning and building feel smaller.**",
        f"**I left {title} thinking less about hype and more about implementation.**",
        "**AI engineering is where curiosity has to become working software.**",
        "**The best learning moments are the ones that change what you notice next.**",
        "**I am learning that real AI work lives in the details between model capability and product impact.**",
    ]
    mid_lines = [
        "**The technical lesson is only valuable when I can connect it to a real workflow, constraint, or user problem.**",
        "**What stood out was not just what the system could do, but what had to be true around it for the system to be useful.**",
        "**This is the kind of applied thinking I want to keep building as an aspiring AI Engineer.**",
        "**Strong AI systems seem to depend as much on judgment and iteration as they do on model choice.**",
        "**The more I learn, the more I care about the bridge between prototypes and dependable tools.**",
    ]
    questions = [
        "What is one engineering tradeoff that matters more in production AI than it does in a demo?",
        "Where do you think aspiring AI Engineers should spend more time: model behavior, data workflows, evaluation, or deployment?",
        "What makes an AI system genuinely useful instead of just technically impressive?",
        "Which practical AI skill has changed the way you think about building products?",
        "How do teams decide when an AI workflow is reliable enough to trust?",
    ]

    post = "\n\n".join(
        [
            openings[0],
            f"I attended {title} and found myself focusing on one practical question: how do these ideas become systems people can actually use? {main_point}",
            mid_lines[0],
            f"{second_point} That is the kind of detail I want to keep training myself to notice as I grow toward AI engineering work: not just the model, but the surrounding product, data, evaluation, and human context.",
            questions[0],
        ]
    )

    return "\n".join(
        [
            "# Generated LinkedIn Post",
            "",
            post,
            "",
            "## 5 Alternate Bold Opening Lines",
            *[f"{index}. {line}" for index, line in enumerate(openings, start=1)],
            "",
            "## 5 Alternate Mid-Post Bold Highlight Lines",
            *[f"{index}. {line}" for index, line in enumerate(mid_lines, start=1)],
            "",
            "## 5 Alternate Thought-Provoking Final Questions",
            *[f"{index}. {line}" for index, line in enumerate(questions, start=1)],
            "",
            "## Suggested People, Companies, or Tools to Tag",
            ", ".join(tag_suggestions) if tag_suggestions else "No clear tag suggestions found in the notes.",
            "",
            "## Suggested Hashtags",
            " ".join(hashtags),
            "",
            "<!-- Style references loaded: " + str(len(style_posts)) + " -->",
            "<!-- Profile context loaded: " + str(len(profile)) + " characters -->",
        ]
    )


def model_post(profile: str, notes: str, style_posts: list[str], model_path: str) -> str:
    llm = load_llm(model_path)
    if not llm:
        return built_in_post(profile, notes, style_posts)

    prompt = f"""Profile:\n{profile}\n\nPrevious LinkedIn posts for style:\n{chr(10).join(style_posts[:8])}\n\nEvent notes:\n{notes}\n\nWrite the requested output exactly with these sections: Final LinkedIn post, 5 alternate bold opening lines, 5 alternate mid-post bold highlight lines, 5 alternate thought-provoking final questions, suggested people/companies/tools to tag, suggested hashtags. Avoid em dashes."""
    return ask_llm(llm, prompt)


def main() -> None:
    args = parse_args()
    notes = read_text_file(args.notes, "Notes file")
    profile = read_text_file(args.profile, "Profile file")
    style_posts = load_style_posts(args.styleDb)
    output = model_post(profile, notes, style_posts, args.modelPath)
    out_path = ensure_parent_dir(args.out)
    out_path.write_text(output, encoding="utf-8")
    print(f"Wrote LinkedIn post draft to {out_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
