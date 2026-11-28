# Circuit Notes: Tech & AI blog (Python static site)

## Run it (VS Code terminal: Ctrl+`)
    python -m venv .venv
    .venv\Scripts\activate           # Mac/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    python build.py --serve          # then open http://localhost:8000
Stop with Ctrl+C. After you edit a post, run the last command again.

## Write a post
    python new_post.py "My title" -c AI -s "One-line summary" --cover cover-ai.svg
Edit the file in posts/ and delete the `draft: true` line to publish.

## Publish free: GitHub Pages
1. Push this folder to a GitHub repo.
2. Repo > Settings > Pages > Source: GitHub Actions.
3. Put your address in site.json "url" and push again.

## Your own domain
Set "domain" and "url" in site.json, push, then enter the domain in Settings > Pages > Custom domain.