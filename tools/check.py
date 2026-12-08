#!/usr/bin/env python3
"""Checks the catalog's entries and builds index.json, the list Musica reads.

    python3 tools/check.py                      # check every entry
    python3 tools/check.py entries/foo.json     # check some
    python3 tools/check.py --index site/index.json   # check all, then write the index

An entry's files are either here, in <kind>/<id>/ (the folder as it's
dropped into Musica), or a zip somewhere else (its "download" and "sha256").
Files here are packed into a zip, the same bytes every time, which --index
writes next to the index and the entry then points at.

For each entry: the fields and their format, then the zip: it must be the one
the entry describes (same sha256), small enough, safe to unpack (no absolute
paths, no "..", no links), laid out as Musica installs it, and saying the same
things as the entry (id, version, permissions, …). Python 3.9+, no packages
needed.
"""
import argparse
import hashlib
import io
import json
import pathlib
import re
import stat
import sys
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
KIND = json.loads((ROOT / "catalog.json").read_text())["kind"]  # "plugins" or "themes"
HOSTED = ROOT / KIND  # <kind>/<id>/: entries whose files are here
PAGES = f"https://musica-org.github.io/{KIND}/"  # where the index and the zips are published

MAX_DOWNLOAD = {"plugins": 5, "themes": 20}[KIND] * 1024 * 1024
MAX_UNPACKED = 4 * MAX_DOWNLOAD
BUILT_IN_THEMES = {"dark", "light", "oled", "expressive"}
PERMISSIONS = {"network", "library", "audio"}

ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
VERSION = re.compile(r"^\d+\.\d+\.\d+([-+][0-9A-Za-z.-]+)?$")
MUSICA = re.compile(r"^\d+\.\d+\.\d+$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

COMMON = {  # key: (required, check, what it should be)
    "id": (True, lambda v: isinstance(v, str) and ID.match(v), "letters, digits, '.', '-' and '_'"),
    "name": (True, lambda v: isinstance(v, str) and 0 < len(v) <= 64, "1 to 64 characters"),
    "author": (True, lambda v: isinstance(v, str) and 0 < len(v) <= 64, "1 to 64 characters"),
    "description": (True, lambda v: isinstance(v, str) and 0 < len(v) <= 300, "1 to 300 characters"),
    "version": (True, lambda v: isinstance(v, str) and VERSION.match(v), "like 1.2.0"),
    "license": (True, lambda v: isinstance(v, str) and 0 < len(v) <= 64, "an SPDX id, like MIT"),
    "homepage": (True, lambda v: isinstance(v, str) and v.startswith("https://"), "an https:// link"),
    "download": (True, lambda v: isinstance(v, str) and v.startswith("https://") and v.endswith(".zip"),
                 "an https:// link to a .zip"),
    "sha256": (True, lambda v: isinstance(v, str) and SHA256.match(v), "64 lowercase hex digits"),
    "musica": (True, lambda v: isinstance(v, str) and MUSICA.match(v), "the oldest Musica it works with, like 0.3.0"),
    "screenshot": (False, lambda v: isinstance(v, str) and v.startswith("https://"), "an https:// link"),
}
FIELDS = dict(COMMON)
if KIND == "plugins":
    FIELDS["api"] = (True, lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 1, "a whole number, 1 or more")
    FIELDS["permissions"] = (True, lambda v: isinstance(v, list) and set(v) <= PERMISSIONS and len(set(v)) == len(v),
                             "a list of network, library, audio")


def fields(entry, path, hosted):
    errors = []
    if not isinstance(entry, dict):
        return ["isn't a JSON object"]
    for key in entry:
        if key not in FIELDS:
            errors.append(f"unknown key {key!r}")
    for key, (required, ok, what) in FIELDS.items():
        if hosted and key in ("download", "sha256"):
            if key in entry:
                errors.append(f"{key!r} is filled in when it's published: its files are in {KIND}/{path.stem}/")
        elif key not in entry:
            if required:
                errors.append(f"{key!r} is missing")
        elif not ok(entry[key]):
            errors.append(f"{key!r} should be {what}")
    if isinstance(entry.get("id"), str) and path.stem != entry["id"]:
        errors.append(f"the file should be named {entry['id']}.json, after the id")
    return errors


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "musica-catalog-check"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError(f"the download is over {MAX_DOWNLOAD // (1024 * 1024)} MB")
    return data


def pack(folder, entry_id):
    """The folder as a zip, its files under <id>/: in name order, with a fixed
    date and mode, so the same files always make the same zip (and sha256)."""
    out, total = io.BytesIO(), 0
    with zipfile.ZipFile(out, "w") as archive:
        for path in sorted(folder.rglob("*"), key=lambda p: p.relative_to(folder).as_posix()):
            name = path.relative_to(folder).as_posix()
            if any(part.startswith(".") for part in name.split("/")):
                raise ValueError(f"{name!r} is hidden: leave it out of {KIND}/{entry_id}/")
            if path.is_symlink():
                raise ValueError(f"{name!r} is a link: put the file itself there")
            if path.is_dir():
                continue
            data = path.read_bytes()
            total += len(data)
            if total > MAX_UNPACKED:
                raise ValueError(f"its files are over {MAX_UNPACKED // (1024 * 1024)} MB")
            info = zipfile.ZipInfo(f"{entry_id}/{name}", date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data, compresslevel=9)
    data = out.getvalue()
    if len(data) > MAX_DOWNLOAD:
        raise ValueError(f"its zip is over {MAX_DOWNLOAD // (1024 * 1024)} MB")
    return data


def unpack(data):
    """The zip's files, by name, after checking it's safe to unpack."""
    archive = zipfile.ZipFile(io.BytesIO(data))
    files, total = {}, 0
    for info in archive.infolist():
        name = info.filename
        if name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name) or ".." in re.split(r"[/\\]", name):
            raise ValueError(f"{name!r} would unpack outside its folder")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError(f"{name!r} is a link")
        total += info.file_size
        if total > MAX_UNPACKED:
            raise ValueError(f"it unpacks to over {MAX_UNPACKED // (1024 * 1024)} MB")
        if not info.is_dir():
            files[name.replace("\\", "/")] = archive.read(info)
    return files


def read_json(files, name):
    try:
        return json.loads(files[name].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"{name} isn't valid JSON: {e}")


def check_plugin(entry, files):
    folder = entry["id"] + "/"
    if any(not name.startswith(folder) for name in files):
        return [f"everything should be in one folder named {folder} (as it's dropped into Musica)"]
    errors = []
    for needed in ("plugin.json", "main.lua"):
        if folder + needed not in files:
            errors.append(f"{folder}{needed} is missing")
    if errors:
        return errors
    manifest = read_json(files, folder + "plugin.json")
    if manifest.get("id", entry["id"]) != entry["id"]:
        errors.append(f"plugin.json's id is {manifest.get('id')!r}, the entry's is {entry['id']!r}")
    if manifest.get("version") != entry["version"]:
        errors.append(f"plugin.json's version is {manifest.get('version')!r}, the entry's is {entry['version']!r}")
    if manifest.get("api") != entry["api"]:
        errors.append(f"plugin.json's api is {manifest.get('api')!r}, the entry's is {entry['api']!r}")
    if sorted(manifest.get("permissions", [])) != sorted(entry["permissions"]):
        errors.append(f"plugin.json asks for {sorted(manifest.get('permissions', []))}, "
                      f"the entry says {sorted(entry['permissions'])}: they must match, people see the entry's")
    return errors


def check_theme(entry, files, catalog_ids):
    single, folder = entry["id"] + ".json", entry["id"] + "/"
    if list(files) == [single]:
        theme_file = single
    elif all(name.startswith(folder) for name in files) and folder + "theme.json" in files:
        theme_file = folder + "theme.json"
    else:
        return [f"the zip should hold {single} alone, or a folder {folder} with theme.json in it"]
    theme = read_json(files, theme_file)
    if not isinstance(theme, dict):
        return [f"{theme_file} isn't a JSON object"]
    errors = []
    if theme.get("name", entry["id"]) != entry["name"]:
        errors.append(f"the theme's name is {theme.get('name')!r}, the entry's is {entry['name']!r}")
    base = theme.get("extends")
    if base is not None and base not in BUILT_IN_THEMES and base not in catalog_ids:
        errors.append(f"it extends {base!r}, which is neither built into Musica nor in this catalog")
    font = theme.get("fonts", {}).get("fontFile") if isinstance(theme.get("fonts"), dict) else None
    if font and folder + font not in files:
        errors.append(f"its font file {font!r} isn't in the zip")
    return errors


def check(path, catalog_ids, offline=False):
    """The entry, what's wrong with it, and its zip when its files are here."""
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return None, [f"isn't valid JSON: {e}"], None
    folder = HOSTED / path.stem
    hosted = folder.is_dir()
    errors = fields(entry, path, hosted)
    if errors or (offline and not hosted):
        return entry, errors, None
    data = None
    try:
        if hosted:
            data = pack(folder, entry["id"])
        else:
            data = download(entry["download"])
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                return entry, [f"the download's sha256 is {hashlib.sha256(data).hexdigest()}, not the entry's"], None
        files = unpack(data)
        errors = check_plugin(entry, files) if KIND == "plugins" else check_theme(entry, files, catalog_ids)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        errors = [f"{KIND}/{path.stem}/: {e}" if hosted else f"the download: {e}"]
    return entry, errors, data if hosted else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("entries", nargs="*", type=pathlib.Path, help="entry files (default: all)")
    parser.add_argument("--index", type=pathlib.Path, help="write the index here once all entries pass")
    parser.add_argument("--offline", action="store_true", help="check the fields only, not the downloads")
    args = parser.parse_args()

    all_paths = sorted((ROOT / "entries").glob("*.json"))
    catalog_ids = {p.stem for p in all_paths}
    paths = args.entries if args.entries and not args.index else all_paths
    entries, zips, failed, orphans = [], {}, 0, 0
    if not args.entries or args.index:  # folders without an entry
        for folder in sorted(HOSTED.iterdir()) if HOSTED.is_dir() else []:
            if folder.name not in catalog_ids:
                orphans += 1
                print(f"{KIND}/{folder.name}/: there's no entries/{folder.name}.json for it")
    for path in paths:
        entry, errors, data = check(path.resolve(), catalog_ids, args.offline)
        name = path.name
        if errors:
            failed += 1
            for error in errors:
                print(f"{name}: {error}")
        else:
            print(f"{name}: ok")
            if data is not None:
                # Files here: the index points at their zip, published beside it.
                zip_name = f"zips/{entry['id']}-{entry['version']}.zip"
                entry["download"] = PAGES + zip_name
                entry["sha256"] = hashlib.sha256(data).hexdigest()
                zips[zip_name] = data
            entries.append(entry)
    if failed or orphans:
        print(f"{failed} of {len(paths)} entries have problems" + (f", {orphans} folders have no entry" if orphans else ""))
        return 1
    if args.index:
        args.index.parent.mkdir(parents=True, exist_ok=True)
        entries.sort(key=lambda e: e["name"].lower())
        index = {"format": 1, "kind": KIND, "entries": entries}
        args.index.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        for zip_name, data in zips.items():
            (args.index.parent / zip_name).parent.mkdir(parents=True, exist_ok=True)
            (args.index.parent / zip_name).write_bytes(data)
        print(f"{args.index}: {len(entries)} {KIND}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
