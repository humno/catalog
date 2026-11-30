"""Imports the selected records of Mackup and the Ludusavi manifest into generated/seeds, at the commits seeds.toml pins.

Rerun it to review: --check reports every seed file that no longer matches its pinned upstream.
"""
import argparse
import json
import re
import sys
import tomllib
import urllib.request
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
SELECTION_FILE = REPOSITORY_ROOT / "tools" / "seeds.toml"
OUTPUT_DIRECTORY = REPOSITORY_ROOT / "generated" / "seeds"
MACKUP_APPLICATIONS = "src/mackup/applications"
LUDUSAVI_MANIFEST = "data/manifest.yaml"
INTEGER_PATTERN = re.compile(r"^-?[0-9]+$")


class SeedError(Exception):
    pass


def fetch_from_github(repository, commit, path):
    url = f"https://raw.githubusercontent.com/{repository}/{commit}/{path}"
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read().decode("utf-8")


def parse_mackup(text):
    parsed = {}
    section = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if section == "application":
            key, _, value = line.partition("=")
            parsed[key.strip()] = value.strip()
        elif section is not None:
            parsed.setdefault(section, []).append(line)
    return parsed


def indentation(line):
    return len(line) - len(line.lstrip(" "))


def split_quoted(text):
    """Returns the quoted scalar at the start of text and what follows its closing quote."""
    if text[0] == "'":
        end = 1
        while True:
            end = text.index("'", end)
            if text[end + 1:end + 2] != "'":
                return text[1:end].replace("''", "'"), text[end + 1:]
            end += 2
    end = 1
    while text[end] != '"':
        end += 2 if text[end] == "\\" else 1
    return json.loads(text[:end + 1]), text[end + 1:]


def parse_scalar(text):
    if text == "{}":
        return {}
    if text == "[]":
        return []
    if text[0] in "\"'":
        return split_quoted(text)[0]
    if text in ("true", "false"):
        return text == "true"
    if text in ("null", "~"):
        return None
    if INTEGER_PATTERN.match(text):
        return int(text)
    return text


def split_key(text):
    """Splits 'key: value' into key and value text; returns None when text is a plain scalar."""
    if text[0] in "\"'":
        key, rest = split_quoted(text)
        return (key, rest[1:].strip()) if rest.startswith(":") else None
    if text.endswith(":"):
        return text[:-1], ""
    key, separator, rest = text.partition(": ")
    return (key, rest.strip()) if separator else None


def parse_block(lines, start, indent):
    if lines[start].lstrip(" ").startswith("- "):
        return parse_list(lines, start, indent)
    return parse_map(lines, start, indent)


def parse_nested(lines, index, indent):
    if index < len(lines) and indentation(lines[index]) > indent:
        return parse_block(lines, index, indentation(lines[index]))
    if index < len(lines) and indentation(lines[index]) == indent and lines[index].lstrip(" ").startswith("- "):
        return parse_list(lines, index, indent)
    return None, index


def parse_map(lines, start, indent):
    parsed = {}
    index = start
    while index < len(lines) and indentation(lines[index]) == indent and not lines[index].lstrip(" ").startswith("- "):
        pair = split_key(lines[index].strip())
        if pair is None:
            raise SeedError(f"expected 'key: value', found: {lines[index].strip()}")
        key, rest = pair
        if rest:
            parsed[key] = parse_scalar(rest)
            index += 1
        else:
            parsed[key], index = parse_nested(lines, index + 1, indent)
    return parsed, index


def parse_list(lines, start, indent):
    parsed = []
    index = start
    while index < len(lines) and indentation(lines[index]) == indent and lines[index].lstrip(" ").startswith("- "):
        item = lines[index].strip()[2:]
        if split_key(item) is None:
            parsed.append(parse_scalar(item))
            index += 1
            continue
        item_lines = [" " * (indent + 2) + item]
        index += 1
        while index < len(lines) and indentation(lines[index]) > indent:
            item_lines.append(lines[index])
            index += 1
        value, _ = parse_map(item_lines, 0, indent + 2)
        parsed.append(value)
    return parsed, index


def manifest_entry(text, title):
    headers = {json.dumps(title, ensure_ascii=False) + ":", title + ":"}
    lines = text.splitlines()
    for start, line in enumerate(lines):
        if line in headers:
            end = start + 1
            while end < len(lines) and (lines[end].startswith(" ") or not lines[end]):
                end += 1
            block = [entry_line for entry_line in lines[start + 1:end] if entry_line.strip()]
            return parse_map(block, 0, 2)[0] if block else {}
    raise SeedError(f"the manifest has no game '{title}'")


def source_of(selection, path):
    return {"repository": selection["repository"], "commit": selection["commit"], "path": path,
            "licence": selection["licence"]}


def mackup_seed(selection, fetch):
    applications = {}
    for catalog_id, cfg_name in selection["applications"].items():
        path = f"{MACKUP_APPLICATIONS}/{cfg_name}.cfg"
        applications[catalog_id] = {"cfg": cfg_name, **parse_mackup(fetch(selection["repository"], selection["commit"], path))}
    return {"source": source_of(selection, MACKUP_APPLICATIONS), "applications": applications}


def ludusavi_seed(selection, fetch):
    manifest = fetch(selection["repository"], selection["commit"], LUDUSAVI_MANIFEST)
    games = {}
    for catalog_id, title in selection["games"].items():
        games[catalog_id] = {"title": title, **manifest_entry(manifest, title)}
    return {"source": source_of(selection, LUDUSAVI_MANIFEST), "games": games}


def render_seeds(selection, fetch):
    seeds = {"mackup.json": mackup_seed(selection["mackup"], fetch),
             "ludusavi.json": ludusavi_seed(selection["ludusavi"], fetch)}
    return {name: json.dumps(seed, indent=2, ensure_ascii=False) + "\n" for name, seed in seeds.items()}


def write_seeds(selection, fetch, output_directory):
    output_directory.mkdir(parents=True, exist_ok=True)
    for name, text in render_seeds(selection, fetch).items():
        (output_directory / name).write_text(text, encoding="utf-8", newline="\n")


def check_seeds(selection, fetch, output_directory):
    differing = []
    for name, text in render_seeds(selection, fetch).items():
        path = output_directory / name
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            differing.append(name)
    return differing


def main(arguments):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report seeds that differ from upstream, write nothing")
    parsed = parser.parse_args(arguments)
    selection = tomllib.loads(SELECTION_FILE.read_text(encoding="utf-8"))
    if parsed.check:
        differing = check_seeds(selection, fetch_from_github, OUTPUT_DIRECTORY)
        for name in differing:
            print(f"{name} differs from its pinned upstream", file=sys.stderr)
        return 1 if differing else 0
    write_seeds(selection, fetch_from_github, OUTPUT_DIRECTORY)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
