# humno/catalog

How humno installs things. App recipes, distros, window managers and bootloaders, read offline from the commit humno pins.

## What is here

- `generated/apps/<id>.json`: one recipe per app, the packages it needs on each distro.
- `curated/apps/<id>.toml`: app entries written by hand, the ones that say where an app keeps its files. A curated
  entry replaces the generated one with the same `id` as a whole; the generator never touches `curated/`.
- `curated/distros/`, `curated/window-managers/`, `curated/bootloaders/`: the other entries written by hand, in TOML.
- `generated/seeds/`: the records imported from Mackup and the Ludusavi manifest, which curated entries cite
  (see "Seeds").

Every entry has an `id` of lowercase words joined by hyphens, and every file is named after its `id`.
humno reads this repository from its `catalog` submodule, pinned to one commit, so two machines on
the same humno commit install the same packages. Your own entries go in your data repo under
`catalog/`, and replace an entry here with the same `id`.

## An app entry

```toml
id = "kubectl"
name = "kubectl"
category = "containers"
sources = ["https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/", "mackup:kubectl"]
unverified = ["locations.macos"]

[install]
arch = { packages = ["kubectl"] }
windows = { winget = ["Kubernetes.kubectl"] }

[locations]
windows = "%USERPROFILE%/.kube"
linux = "~/.kube"
macos = "~/.kube"

[files]
settings = ["config"]
encrypted = ["config"]
local = ["cache/"]
```

- `install` names at least one platform. A distro key (`arch`, `debian`, `fedora`) holds `packages`, `aur`,
  `flatpak`, `repo_setup` and `services`; `windows` holds `winget`, a list of winget package ids.
- `locations` is the app's base folder per OS and install method: `windows` starts with `%APPDATA%`,
  `%LOCALAPPDATA%` or `%USERPROFILE%`; `linux` and `macos` start with `~`; `flatpak` starts with `~/.var/app/`.
  Paths use forward slashes.
- `files` sorts what is inside every location into four classes, each a list of paths relative to the location
  (a trailing `/` is a folder, `.` the whole location, `*` one path segment):

  | class | what happens to it |
  |---|---|
  | `settings` | into git through chezmoi; those also listed in `encrypted` are secrets, encrypted with age |
  | `portable` | a synced folder at `files.priority`, linked into the app's location on each OS |
  | `backup` | a synced folder at priority 0: it stays on its device and the cluster keeps a copy per device |
  | `local` | never leaves the device |

  A path has one spelling: no `:`, no backslash, and no `.`, `..` or empty segment inside it. It is in at most one
  class, and the most specific path wins, so `local = ["assets/"]` carves a folder out of `portable = ["."]`. `own_sync = true` says the app carries its data itself through an account: nothing is synced,
  and only `local` may be listed. `files` other than `own_sync` needs `locations`. An app with no `files` is local.
  A `portable` or `backup` path is carried as one synced folder, so it is `.` or a folder ending in `/`, without
  `*`. `priority`, an integer from 0 to 100, is the priority of the `portable` paths (essential 80 and up, working
  50 to 79), required when `portable` lists a path and refused otherwise.
- `sources` names where every location and path was read: the app's documentation or a seed
  (`mackup:<cfg>`, `ludusavi:<title>`). `unverified` lists the keys nobody has confirmed yet, as dotted paths
  (`locations.flatpak`, `files.portable`), so a key that itself contains a dot cannot be named; `notes` is free
  text.
- `category`, `tags`, `services`, `config` and `config_files` are as in the generated entries. A `config.files` path may not be one of the entry's `settings`: those belong to the setup tool, which carries them through chezmoi, so no file has two owners. The top-level keys
  come before the first table, or TOML files them under it.

`humno validate` checks every rule above.

## Seeds

`tools/import_seeds.py` imports the records `tools/seeds.toml` selects, at the upstream commits it pins, into
`generated/seeds/`; `python tools/import_seeds.py --check` reports a seed that no longer matches its pin, and
`python -m unittest discover tools` runs its tests. Only the selected records are imported: an app without a
curated entry is not synced.

| seed | upstream | licence |
|---|---|---|
| `mackup.json` | [Mackup](https://github.com/lra/mackup)'s application database | GPL-3.0, so this file is GPL-3.0 |
| `ludusavi.json` | the [Ludusavi manifest](https://github.com/mtkennerly/ludusavi-manifest) | MIT; its data is compiled from [PCGamingWiki](https://www.pcgamingwiki.com), CC BY-NC-SA 3.0 |
