#!/usr/bin/env python3
"""Visual QA — analyze game screenshots via the unofficial gemini-webapi.

Three modes:
  Static:   visual_qa.py [--context "..."] reference.png screenshot.png
  Dynamic:  visual_qa.py [--context "..."] reference.png frame1.png frame2.png ...
  Question: visual_qa.py --question "what's wrong?" screenshot.png [frame2.png ...]

Static mode (2 images): reference + single game screenshot. For static scenes.
Dynamic mode (3+ images): reference + frame sequence at 2 FPS cadence. For motion.
Question mode: free-form question + any number of screenshots. No reference needed.

--context: Task context (Goal, Requirements, Verify) for goal verification.
--question: Free-form question about the screenshots (replaces reference-based modes).
--model: Override model (default: gemini-3-pro). Must be a value gemini-webapi recognizes.
--log: Path to JSONL log file for debug logging.
Requires: GEMINI_COOKIE_1PSID (and optionally GEMINI_COOKIE_1PSIDTS), or browser-cookie3
auto-detection from a logged-in browser profile.
"""

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent
STATIC_PROMPT = PROMPTS_DIR / "static_prompt.md"
DYNAMIC_PROMPT = PROMPTS_DIR / "dynamic_prompt.md"
QUESTION_PROMPT = PROMPTS_DIR / "question_prompt.md"

DEFAULT_MODEL = "gemini-3-pro"


def _gemini_webapi_call(prompt: str, image_paths: list[Path], model: str) -> str:
    """Send prompt + image attachments through gemini-webapi and return response text."""
    try:
        from gemini_webapi import GeminiClient
    except ImportError as e:
        raise RuntimeError(
            "gemini-webapi not installed. Run: pip install gemini-webapi[browser-cookie3]"
        ) from e

    psid = os.environ.get("GEMINI_COOKIE_1PSID")
    psidts = os.environ.get("GEMINI_COOKIE_1PSIDTS", "")

    async def _run() -> str:
        client = GeminiClient(psid, psidts) if psid else GeminiClient()
        await client.init()
        try:
            files = [str(p) for p in image_paths] if image_paths else None
            response = await client.generate_content(prompt, files=files, model=model)
            return response.text or ""
        finally:
            await client.close()

    return asyncio.run(_run())


def log_entry(log_path, *, mode, model, query, files, output):
    """Append a JSONL log entry."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "model": model,
        "query": query,
        "files": files,
        "output": output,
    }
    with open(log_path, "a") as f:
        f.write(json.dumps(entry) + "\n")


def main():
    args = sys.argv[1:]
    context = None
    question = None
    model = DEFAULT_MODEL
    log_path = None

    # Parse named flags
    while len(args) >= 2:
        if args[0] == "--context":
            context = args[1]
            args = args[2:]
        elif args[0] == "--question":
            question = args[1]
            args = args[2:]
        elif args[0] == "--model":
            model = args[1]
            args = args[2:]
        elif args[0] == "--log":
            log_path = args[1]
            args = args[2:]
        else:
            break

    if question:
        # Question mode: just screenshots, no reference
        if len(args) < 1:
            print(f"Usage: {sys.argv[0]} --question \"...\" <screenshot.png> [frame2.png ...]", file=sys.stderr)
            sys.exit(1)
        paths = [Path(p) for p in args]
        for p in paths:
            if not p.exists():
                print(f"Error: {p} not found", file=sys.stderr)
                sys.exit(1)

        prompt = QUESTION_PROMPT.read_text()
        prompt += f"\n\n## Question\n\n{question}\n"
        if context:
            prompt += f"\n## Additional Context\n\n{context}\n"

        labels = []
        for i, p in enumerate(paths, 1):
            tag = "Screenshot" if len(paths) == 1 else f"Frame {i}"
            labels.append(f"{tag}: attached file #{i} ({p.name})")
        prompt += "\n\n## Attachments\n\n" + "\n".join(labels) + "\n"

        mode = "question"
        query = question
        desc = f"question ({len(paths)} image{'s' if len(paths) != 1 else ''})"
    else:
        # Reference-based modes (static/dynamic)
        if len(args) < 2:
            print(f"Usage: {sys.argv[0]} [--context \"...\"] <reference.png> <screenshot.png> [frame2.png ...]", file=sys.stderr)
            print(f"       {sys.argv[0]} --question \"...\" <screenshot.png> [frame2.png ...]", file=sys.stderr)
            sys.exit(1)

        paths = [Path(p) for p in args]
        for p in paths:
            if not p.exists():
                print(f"Error: {p} not found", file=sys.stderr)
                sys.exit(1)

        static = len(paths) == 2
        prompt = (STATIC_PROMPT if static else DYNAMIC_PROMPT).read_text()
        if context:
            prompt += f"\n\n## Task Context\n\n{context}\n"

        labels = [f"Reference (visual target): attached file #1 ({paths[0].name})"]
        if static:
            labels.append(f"Game screenshot: attached file #2 ({paths[1].name})")
            mode = "static"
            desc = "static (reference + screenshot)"
        else:
            for i, p in enumerate(paths[1:], 1):
                labels.append(f"Frame {i}: attached file #{i + 1} ({p.name})")
            mode = "dynamic"
            desc = f"dynamic (reference + {len(paths) - 1} frames)"
        prompt += "\n\n## Attachments\n\n" + "\n".join(labels) + "\n"

        query = context or ""

    print(f"Analyzing {desc} with {model}...", file=sys.stderr)
    try:
        output = _gemini_webapi_call(prompt, paths, model)
    except Exception as e:
        print(f"Error: gemini-webapi call failed: {e}", file=sys.stderr)
        sys.exit(1)

    if not output:
        print("Error: gemini-webapi returned no text (possible safety block or auth issue)", file=sys.stderr)
        sys.exit(1)

    print(output)

    if log_path:
        log_entry(log_path, mode=mode, model=model, query=query,
                  files=[str(p) for p in paths], output=output)


if __name__ == "__main__":
    main()
