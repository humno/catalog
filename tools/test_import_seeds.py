import json
import tempfile
import unittest
from pathlib import Path

import import_seeds

MANIFEST = '''---
"! A Game !":
  launch:
    "<base>/game.exe":
      - when:
          - bit: 64
            os: windows
            store: steam
  steam:
    id: 449940
"Minecraft: Java Edition":
  files:
    "<home>/.minecraft/saves":
      tags:
        - save
      when:
        - os: linux
    "<winAppData>/.minecraft/saves":
      tags:
        - save
      when:
        - os: windows
  installDir:
    Minecraft: {}
Other:
  alias: "Minecraft: Java Edition"
'''

MACKUP_CFG = '''[application]
name = Git

[configuration_files]
.gitconfig

[xdg_configuration_files]
git/config
git/ignore
'''


class ManifestTest(unittest.TestCase):
    def test_finds_an_entry_by_its_quoted_title(self):
        entry = import_seeds.manifest_entry(MANIFEST, "Minecraft: Java Edition")
        self.assertEqual(
            {
                "<home>/.minecraft/saves": {"tags": ["save"], "when": [{"os": "linux"}]},
                "<winAppData>/.minecraft/saves": {"tags": ["save"], "when": [{"os": "windows"}]},
            },
            entry["files"],
        )
        self.assertEqual({"Minecraft": {}}, entry["installDir"])

    def test_reads_lists_of_tables_and_integers(self):
        entry = import_seeds.manifest_entry(MANIFEST, "! A Game !")
        self.assertEqual([{"when": [{"bit": 64, "os": "windows", "store": "steam"}]}],
                         entry["launch"]["<base>/game.exe"])
        self.assertEqual({"id": 449940}, entry["steam"])

    def test_reads_an_unquoted_title(self):
        self.assertEqual({"alias": "Minecraft: Java Edition"}, import_seeds.manifest_entry(MANIFEST, "Other"))

    def test_a_missing_title_is_an_error(self):
        with self.assertRaises(import_seeds.SeedError):
            import_seeds.manifest_entry(MANIFEST, "Not There")


class MackupTest(unittest.TestCase):
    def test_reads_every_section_in_order(self):
        self.assertEqual(
            {"name": "Git", "configuration_files": [".gitconfig"],
             "xdg_configuration_files": ["git/config", "git/ignore"]},
            import_seeds.parse_mackup(MACKUP_CFG),
        )


class ImportTest(unittest.TestCase):
    SELECTION = {
        "mackup": {"repository": "lra/mackup", "commit": "a" * 40, "licence": "GPL-3.0",
                   "applications": {"git": "git"}},
        "ludusavi": {"repository": "mtkennerly/ludusavi-manifest", "commit": "b" * 40, "licence": "MIT",
                     "games": {"minecraft": "Minecraft: Java Edition"}},
    }

    def fetch(self, repository, commit, path):
        self.fetched.append((repository, commit, path))
        return MACKUP_CFG if repository == "lra/mackup" else MANIFEST

    def setUp(self):
        self.fetched = []

    def test_writes_each_seed_with_its_source(self):
        with tempfile.TemporaryDirectory() as output:
            import_seeds.write_seeds(self.SELECTION, self.fetch, Path(output))
            mackup = json.loads((Path(output) / "mackup.json").read_text(encoding="utf-8"))
            ludusavi = json.loads((Path(output) / "ludusavi.json").read_text(encoding="utf-8"))
        self.assertEqual("a" * 40, mackup["source"]["commit"])
        self.assertEqual("GPL-3.0", mackup["source"]["licence"])
        self.assertEqual([".gitconfig"], mackup["applications"]["git"]["configuration_files"])
        self.assertEqual("Minecraft: Java Edition", ludusavi["games"]["minecraft"]["title"])
        self.assertIn("<home>/.minecraft/saves", ludusavi["games"]["minecraft"]["files"])
        self.assertIn(("lra/mackup", "a" * 40, "src/mackup/applications/git.cfg"), self.fetched)
        self.assertIn(("mtkennerly/ludusavi-manifest", "b" * 40, "data/manifest.yaml"), self.fetched)

    def test_check_reports_a_seed_that_differs_from_upstream(self):
        with tempfile.TemporaryDirectory() as output:
            import_seeds.write_seeds(self.SELECTION, self.fetch, Path(output))
            self.assertEqual([], import_seeds.check_seeds(self.SELECTION, self.fetch, Path(output)))
            (Path(output) / "mackup.json").write_text("{}\n", encoding="utf-8")
            self.assertEqual(["mackup.json"], import_seeds.check_seeds(self.SELECTION, self.fetch, Path(output)))

    def test_output_is_byte_stable_with_lf_endings(self):
        with tempfile.TemporaryDirectory() as output:
            import_seeds.write_seeds(self.SELECTION, self.fetch, Path(output))
            first = (Path(output) / "ludusavi.json").read_bytes()
            import_seeds.write_seeds(self.SELECTION, self.fetch, Path(output))
            self.assertEqual(first, (Path(output) / "ludusavi.json").read_bytes())
        self.assertNotIn(b"\r", first)
        self.assertTrue(first.endswith(b"}\n"))


if __name__ == "__main__":
    unittest.main()
