# Musica themes

The catalog of themes for [Musica](https://github.com/musica-org/musica): what Musica will show when you browse for themes.

**Status:** the catalog is open for entries; browsing and installing from
inside Musica is coming. Until then, each entry's `homepage` says how to
install it by hand.

## How it works
- Each theme lives in its author's own repository and is published there as
  a release `.zip`.
- This repository lists them: one file per theme in `entries/`, saying what
  it is and where its zip is, with the zip's sha256. The checksum pins the
  exact zip that was reviewed: if the zip changes, the entry no longer
  matches and it isn't offered.
- On every change, CI checks the entries (`tools/check.py`) and publishes
  them as one `index.json` on GitHub Pages:
  `https://musica-org.github.io/themes/index.json`. That's what Musica reads.
  It's fetched when you open the browse page, and in the background when
  Musica starts and every 30 minutes, to tell you when a theme you installed
  has an update. Options › updates in Musica turns the background checks off.

## Adding your theme
1. Publish the theme as a `.zip` in a release of your repository (see
   [The zip](#the-zip)).
2. Fork this repository and add `entries/<id>.json` (see
   [The entry](#the-entry)).
3. Check it: `python3 tools/check.py entries/<id>.json` (Python 3.9+,
   nothing to install).
4. Open a pull request. CI runs the same check; then someone reviews it.

**Updating** is the same: publish a new release, then a pull request
changing `version`, `download` and `sha256`. **Removing** your theme: a pull
request deleting its entry, or open an issue.

## The entry
```json
{
    "id": "my-theme",
    "name": "My theme",
    "author": "you",
    "description": "What it does, in a sentence or two.",
    "version": "1.0.0",
    "license": "MIT",
    "homepage": "https://github.com/you/my-theme",
    "download": "https://github.com/you/my-theme/releases/download/v1.0.0/my-theme.zip",
    "sha256": "…",
    "musica": "0.3.0"
}
```

| Key | Required | |
|---|---|---|
| `id` | yes | Letters, digits, `.`, `-`, `_`. The entry's file name, and the folder it installs as. Keep it across versions. |
| `name` | yes | As shown in Musica. |
| `author` | yes | You. |
| `description` | yes | Up to 300 characters. |
| `version` | yes | Like `1.2.0`. |
| `license` | yes | An [SPDX id](https://spdx.org/licenses/): `MIT`, `GPL-3.0-or-later`, `CC-BY-4.0`, … |
| `homepage` | yes | Where people read about it and report problems. |
| `download` | yes | The release `.zip` (`https://`, up to 20 MB). |
| `sha256` | yes | The zip's checksum: `sha256sum my-theme.zip`. |
| `musica` | yes | The oldest Musica version it works with. |
| `screenshot` | no | An `https://` link to a picture of it. |

## The zip
The zip holds what goes in Musica's themes folder, named after the id: either
the theme's file alone, or its folder (for themes with their own font or
icons):

```
my-theme.zip               my-theme.zip
  my-theme.json              my-theme/
                               theme.json
                               MyFont.ttf
                               icons/pause.svg
```

The theme's `name` must be the entry's. A theme may `extend` a built-in
theme (`dark`, `light`, `oled`, `expressive`) or another theme in this
catalog (Musica will install that one with it). The format is Musica's
[`docs/themes.md`](https://github.com/musica-org/musica/blob/master/docs/themes.md),
and [Musica Theme Creator](https://github.com/musica-org/theme-creator)
makes them without writing JSON.

## Rules
- **Yours to share.** You made it, or its license lets you share it. A
  bundled font or icon set comes with its license file in the zip (most
  fonts: the SIL Open Font License; Google's Material Symbols: Apache 2.0).
- **Readable.** Text stays readable on what it's drawn on: Musica Theme
  Creator warns about colours that are hard to tell apart.
- **No logos or names** of other companies or apps (no "Spotify theme").
- A theme that breaks these rules is removed.

## License
The catalog (the entries and the tools) is MIT: see [LICENSE](LICENSE). Each
theme keeps its own license, named in its entry.
