import argparse
import datetime
import json
import os
import re
from pathlib import Path
import requests

QUEUE_PATH = Path("3.45-work/config/topics_queue.json")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:36] or "ai-tip"


def pick_topic(custom_topic: str) -> dict:
    if custom_topic.strip():
        return {"slug": slugify(custom_topic), "tag": "AI & DEV", "brief": custom_topic.strip()}
    data = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    used = set(data.get("used", []))
    for item in data.get("topics", []):
        if item["slug"] not in used:
            data.setdefault("used", []).append(item["slug"])
            QUEUE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
            return item
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M")
    return {"slug": f"ai-dev-{stamp}", "tag": "AI & DEV", "brief": "One practical AI tool or coding tip developers can use today"}


def call_groq(topic: dict) -> dict:
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GROQ_API_KEY secret.")
    prompt = f"""Write a tight 30-38 second YouTube Short script about: {topic['brief']}
Return ONLY valid JSON with these exact keys:
{{
  "title": "Punchy YouTube Short title under 70 chars #Shorts",
  "description": "2 short sentences + 3 hashtags",
  "tags": ["ai tools", "coding tips", "shorts"],
  "badge": "{topic['tag']}",
  "beats": [
    {{"theme": "light", "label": "HOOK", "headline": "Short headline (3-6 words)", "accent": "1-2 word italic emphasis", "voice": "Punchy spoken hook sentence", "code": ""}},
    {{"theme": "dark", "label": "POINT 1", "headline": "Step 1 headline", "accent": "keyword", "voice": "Spoken sentence for step 1", "code": "optional short command/snippet"}},
    {{"theme": "light", "label": "POINT 2", "headline": "Step 2 headline", "accent": "keyword", "voice": "Spoken sentence for step 2", "code": ""}},
    {{"theme": "dark", "label": "POINT 3", "headline": "Step 3 headline", "accent": "keyword", "voice": "Spoken sentence for step 3", "code": ""}},
    {{"theme": "light", "label": "CTA", "headline": "Follow for daily tips", "accent": "daily tips", "voice": "Follow for daily AI tools and coding tips.", "code": ""}}
  ]
}}"""
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.6,
            "response_format": {"type": "json_object"},
        },
        timeout=60,
    )
    resp.raise_for_status()
    return json.loads(resp.json()["choices"][0]["message"]["content"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", default="")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    topic = pick_topic(args.topic)
    script = call_groq(topic)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M")
    script["id"] = f"{stamp}-{topic['slug']}"
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(script, indent=2), encoding="utf-8")
    print(f"Generated script: {script['id']}")


if __name__ == "__main__":
    main()
