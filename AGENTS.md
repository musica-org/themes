# AGENTS.md

## Overview
The catalog of Musica themes: `entries/<id>.json`, one per theme, checked by
`tools/check.py` and published as `index.json` on GitHub Pages
(`.github/workflows/publish.yml`), which Musica reads. The themes themselves
live in their authors' repositories. Format and rules: `README.md`.

## Checking
```sh
python3 tools/check.py                 # every entry, downloads included
python3 tools/check.py --offline       # fields only
python3 tools/check.py --index site/index.json
```

## Conventions
- `tools/check.py` is shared with the other catalog (`musica-org/plugins`,
  `musica-org/themes`): keep both copies the same. It reads the kind from
  `catalog.json`.
- Python 3.9+, standard library only.
- Read `CONTRIBUTING.md`, especially "AI usage", before every commit, and
  follow it: conventional commits, signed by the agent with its own name.
- Never add entries for demo or test themes.
