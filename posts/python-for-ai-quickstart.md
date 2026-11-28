---
title: Python for AI: your first script
date: 2026-11-25
category: Tutorials
cover: cover-python.svg
summary: Set up a clean Python environment and run your first script from the VS Code terminal.
---

Python is the main language of AI work, and VS Code's built-in terminal is all you need to start.

## Set up a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install streamlit
```

## Run something

```python
words = "tech and ai in plain english".split()
print({w: len(w) for w in words})
```

Save it as `hello.py` and run `python hello.py`. Next step: read a file, then call a library.

