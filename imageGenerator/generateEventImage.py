from __future__ import annotations

import argparse
import random
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from shared.database.dbUtils import ensure_parent_dir, read_text_file


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a LinkedIn-ready image prompt and optional local image.")
    parser.add_argument("--eventContent", required=True)
    parser.add_argument("--imageBrief", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--steps", type=int, default=4)
    parser.add_argument("--width", type=int, default=768)
    parser.add_argument("--height", type=int, default=512)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--modelId", default="segmind/tiny-sd")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--skipGeneration", action="store_true")
    return parser.parse_args()


def build_prompt(event_content: str, image_brief: str) -> str:
    marker = "[Actual notes go below]"
    if marker.lower() in event_content.lower():
        event_content = re.split(re.escape(marker), event_content, maxsplit=1, flags=re.IGNORECASE)[1]
    summary_lines = [line.strip("-• ") for line in event_content.splitlines() if len(line.strip()) > 30][:8]
    summary = " ".join(summary_lines)[:1200]
    return (
        "Professional LinkedIn-ready cinematic visual about an AI learning event. "
        "Show practical AI engineering, data workflows, dashboards, model evaluation, and real-world software systems where relevant. "
        "Polished editorial lighting, credible technology environment, human but not staged, no readable text, no logos unless explicitly requested. "
        f"Event context: {summary}. "
        f"Creative brief: {image_brief.strip()}. "
        "Avoid infographic-heavy composition, fake stock-photo expressions, distorted hands, and green-screen portrait style."
    )


def generate_image(prompt: str, args: argparse.Namespace, out_path: Path) -> None:
    if args.device == "cpu" and args.width * args.height > 768 * 512:
        raise RuntimeError("Image generation unavailable on CPU at this size. Use smaller --width/--height, --device cuda, or --skipGeneration.")

    try:
        import torch
        from diffusers import AutoPipelineForText2Image
    except ImportError:
        raise RuntimeError("diffusers and torch are not installed. Install them or run with --skipGeneration to create only the prompt.")

    generator = torch.Generator(device=args.device).manual_seed(args.seed if args.seed is not None else random.randint(1, 999999))
    dtype = torch.float16 if args.device != "cpu" else torch.float32
    pipe = AutoPipelineForText2Image.from_pretrained(args.modelId, torch_dtype=dtype)
    pipe = pipe.to(args.device)
    image = pipe(
        prompt=prompt,
        num_inference_steps=args.steps,
        width=args.width,
        height=args.height,
        generator=generator,
    ).images[0]
    image.save(out_path)


def main() -> None:
    args = parse_args()
    event_content = read_text_file(args.eventContent, "Event content file")
    image_brief = read_text_file(args.imageBrief, "Image brief file")
    out_path = ensure_parent_dir(args.out)
    prompt = build_prompt(event_content, image_brief)
    prompt_path = out_path.with_suffix(".txt")
    prompt_path.write_text(prompt, encoding="utf-8")

    if args.skipGeneration:
        print(f"Wrote image prompt to {prompt_path}")
        return

    generate_image(prompt, args, out_path)
    print(f"Wrote generated image to {out_path}")
    print(f"Wrote image prompt to {prompt_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
