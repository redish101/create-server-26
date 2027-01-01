import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_client_pack import validate_manifest  # noqa: E402
from scripts.validate_manifests import (  # noqa: E402
    CLIENT_IDS,
    OPTIONAL_IDS,
    SERVER_IDS,
    SERVER_ONLY_IDS,
    validate_repository,
    validate_server_lock,
    validate_server_lock as _validate_server_lock,
)


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server_lock = json.loads((ROOT / "server" / "mods.lock.json").read_text(encoding="utf-8"))
        cls.client_manifest = json.loads((ROOT / "client" / "mods.json").read_text(encoding="utf-8"))

    def test_committed_manifests_are_valid(self):
        self.assertEqual(validate_repository(ROOT), [])

    def test_pinned_counts_versions_and_optional_flags(self):
        self.assertEqual([mod["id"] for mod in self.server_lock["mods"]], SERVER_IDS)
        self.assertEqual(len(self.client_manifest["mods"]), len(CLIENT_IDS))
        self.assertEqual(
            {mod["id"] for mod in self.client_manifest["mods"] if mod["optional"]},
            OPTIONAL_IDS,
        )
        self.assertEqual(self.client_manifest["minecraft"], "1.21.1")
        self.assertEqual(self.client_manifest["neoforge"], "21.1.269")
        self.assertEqual(self.server_lock["neoforge"], "21.1.269")

    def test_every_server_mod_is_in_client_pack(self):
        client_ids = {mod["id"] for mod in self.client_manifest["mods"]}
        server_ids = {mod["id"] for mod in self.server_lock["mods"]}
        self.assertEqual(SERVER_ONLY_IDS, {"skinrestorer"})
        self.assertEqual(client_ids & server_ids, server_ids - SERVER_ONLY_IDS)
        self.assertNotIn("skinrestorer", client_ids)
        self.assertEqual(len(server_ids), 15)
        self.assertEqual(len(client_ids), 27)

    def test_factory_graph_is_not_included_and_no_mod_is_source_built(self):
        server_ids = {mod["id"] for mod in self.server_lock["mods"]}
        client_ids = {mod["id"] for mod in self.client_manifest["mods"]}
        self.assertNotIn("factory-graph", server_ids)
        self.assertNotIn("factory-graph", client_ids)
        for mod in self.server_lock["mods"]:
            self.assertIn("download", mod)
            self.assertNotIn("build", mod)
            self.assertIs(mod["serverOnly"], mod["id"] in SERVER_ONLY_IDS)

    def test_client_manifest_rejects_duplicate_filename(self):
        manifest = copy.deepcopy(self.client_manifest)
        manifest["mods"][1]["filename"] = manifest["mods"][0]["filename"]
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_client_manifest_rejects_optional_category_mismatch(self):
        manifest = copy.deepcopy(self.client_manifest)
        manifest["mods"][0]["optional"] = True
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_server_lock_rejects_wrong_server_only_flag(self):
        lock = copy.deepcopy(self.server_lock)
        lock["mods"][0]["serverOnly"] = True
        self.assertNotEqual(validate_server_lock(lock), [])

    def test_server_lock_requires_skinrestorer_to_be_server_only(self):
        lock = copy.deepcopy(self.server_lock)
        skinrestorer = next(mod for mod in lock["mods"] if mod["id"] == "skinrestorer")
        skinrestorer["serverOnly"] = False
        self.assertNotEqual(validate_server_lock(lock), [])


if __name__ == "__main__":
    unittest.main()
