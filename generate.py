
import os
import json
import re
import time
from pathlib import Path
from datetime import datetime, timezone

from google import genai
from google.genai import types

ROOT = Path(".")
MEMORY = ROOT / "memory"
OUTPUT = ROOT / "output"

MEMORY.mkdir(exist_ok=True)
OUTPUT.mkdir(exist_ok=True)

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

CONFIG = json.loads(
    (ROOT / "config.json").read_text(encoding="utf-8")
)

def read_file(path, default=""):
    p = Path(path)
    return p.read_text(encoding="utf-8") if p.exists() else default

def save_file(path, content):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(content, encoding="utf-8")

def load_json(path, default):
    try:
        return json.loads(read_file(path))
    except Exception:
        return default

def ask_gemini(client, prompt, temperature=0.7):
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=6000
        )
    )
    if not response.text:
        raise RuntimeError("Gemini returned an empty response")
    return response.text

def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing")

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=3000000,
            retry_options=types.HttpRetryOptions(
                attempts=5,
                initial_delay=2,
                max_delay=30,
                exp_base=2,
                http_status_codes=[408, 429, 500, 502, 503, 504]
            )
        )
    )

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    history_path = MEMORY / "content_history.json"
    lessons_path = MEMORY / "lessons_learned.md"
    strategy_path = ROOT / "prompt_memory.md"

    history = load_json(history_path, {
        "published_or_generated_topics": [],
        "recent_hooks": [],
        "last_run": None
    })

    strategy = read_file(strategy_path)
    lessons = read_file(lessons_path)

    config_text = json.dumps(
        CONFIG, ensure_ascii=False, indent=2
    )

    history_text = json.dumps(
        history, ensure_ascii=False, indent=2
    )

    # STEP 1: STRATEGY AND CONTENT GENERATION

    planner_prompt = f"""
{strategy}

Additional lessons from previous runs:
{lessons}

Business configuration:
{config_text}

Previous content history:
{history_text}

Today: {today}

Act as a senior Instagram marketing strategist.

First analyze the previous content and choose a fresh,
non-repetitive content strategy for today.

Then create a complete Persian Instagram content package:

1. One educational or commercial Instagram post:
   - Hook
   - Main text
   - Caption
   - CTA
   - Hashtags
   - Visual design direction

2. Three connected Instagram stories:
   - Story 1: Attention
   - Story 2: Value or product discovery
   - Story 3: CTA

3. One Instagram Reel:
   - Hook in first 3 seconds
   - Scene-by-scene storyboard
   - Voice-over
   - On-screen text
   - Caption
   - CTA

4. Explain why these topics were selected.

Important:
- Write in natural Persian.
- Do not invent products or prices.
- Do not repeat recent topics.
- Do not reproduce copyrighted lyrics or complete tablatures.
- Make the content relevant to Frued and guitar players.
- Avoid generic marketing language.

Return the complete draft in Persian.
"""

    draft = ask_gemini(client, planner_prompt)

    save_file(
        OUTPUT / f"draft-{today}.md",
        draft
    )

    # STEP 2: CRITIC AND SELF IMPROVEMENT

    critic_prompt = f"""
You are now an independent senior content editor.

Review the following content created for Frued.

Evaluate:
- Audience relevance
- Originality
- Hook strength
- Educational value
- Commercial potential
- Persian writing quality
- CTA quality
- Repetition
- Factual accuracy

Give the draft a score from 1 to 10 in each category.

Then rewrite and improve the complete content package.

At the end, include a section exactly named:

LESSONS_FOR_NEXT_RUN

In that section write 3 to 5 short, actionable lessons
that can improve future content.

Do not claim that actual Instagram performance was measured.
You only have access to the supplied content history.

DRAFT:
{draft}
"""

    reviewed = ask_gemini(
        client,
        critic_prompt,
        temperature=0.4
    )

    save_file(
        OUTPUT / f"content-{today}.md",
        reviewed
    )

    # STEP 3: EXTRACT AND SAVE LEARNINGS

    match = re.search(
        r"LESSONS_FOR_NEXT_RUN\s*:?\s*(.*)",
        reviewed,
        flags=re.IGNORECASE | re.DOTALL
    )

    if match:
        new_lessons = match.group(1).strip()
        if new_lessons:
            old_lessons = lessons.strip()
            combined = (
                old_lessons
                + "\n\n## Lessons from "
                + today
                + "\n"
                + new_lessons
            )
            save_file(
                lessons_path,
                combined[-20000:]
            )

    # STEP 4: UPDATE CONTENT HISTORY

    history.setdefault("published_or_generated_topics", [])
    history.setdefault("recent_hooks", [])

    history["published_or_generated_topics"].append({
        "date": today,
        "summary": draft[:1200]
    })

    history["published_or_generated_topics"] = (
        history["published_or_generated_topics"][-60:]
    )

    history["last_run"] = today

    save_file(
        history_path,
        json.dumps(history, ensure_ascii=False, indent=2)
    )

    print("Daily content generated.")
    print("Self-review completed.")
    print("Learning memory updated.")

    client.close()

if __name__ == "__main__":
    main()
