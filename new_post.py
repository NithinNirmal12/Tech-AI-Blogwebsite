"""Create a new draft post.
   python new_post.py "My title" -c AI -s "One-line summary" --cover cover-ai.svg"""
import argparse
import re
from datetime import date
from pathlib import Path

p = argparse.ArgumentParser(description="Create a new blog post (as a draft).")
p.add_argument("title")
p.add_argument("-c", "--category", default="AI")
p.add_argument("-s", "--summary", default="")
p.add_argument("--cover", default="", help="file name in static/ or a full image link")
a = p.parse_args()

slug = re.sub(r"[^a-z0-9]+", "-", a.title.lower()).strip("-")
path = Path(__file__).parent / "posts" / f"{slug}.md"
if path.exists():
    raise SystemExit(f"Already exists: {path}")
path.write_text(
    f"---\ntitle: {a.title}\ndate: {date.today().isoformat()}\ncategory: {a.category}\n"
    f"cover: {a.cover}\nsummary: {a.summary}\ndraft: true\n---\n\nWrite your post here in Markdown.\n",
    encoding="utf-8",
)
print(f"Created {path}\nRemove the 'draft: true' line when it's ready to publish.")