import copy
import hashlib
import sys
import tempfile
import threading
import unittest
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_client_pack import (  # noqa: E402
    ChecksumError,
    build_zip,
    validate_manifest,
)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass


class ClientPackTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.serve = self.root / "serve"
        self.serve.mkdir()
        self.files = {"alpha.jar": b"alpha-jar-bytes" * 100, "beta.jar": b"beta-jar-bytes" * 50}
        for name, data in self.files.items():
            (self.serve / name).write_bytes(data)
        handler = partial(QuietHandler, directory=str(self.serve))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        base = f"http://127.0.0.1:{self.server.server_port}"
        self.manifest = {
            "schemaVersion": 1,
            "minecraft": "1.21.1",
            "neoforge": "21.1.269",
            "java": 21,
            "mods": [
                self._mod("alpha", "alpha.jar", base + "/alpha.jar", "client-core", False, False),
                self._mod("beta", "beta.jar", base + "/beta.jar", "client-optional", True, False),
            ],
        }

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def _mod(self, mod_id, filename, url, category, optional, server_required):
        data = self.files[filename]
        return {
            "id": mod_id,
            "name": mod_id.title(),
            "modIds": [mod_id],
            "version": "1.0.0",
            "filename": filename,
            "url": url,
            "sha512": hashlib.sha512(data).hexdigest(),
            "size": len(data),
            "source": {"platform": "test", "url": url},
            "optional": optional,
            "serverRequired": server_required,
            "category": category,
            "notes": "test fixture",
        }

    def test_build_zip_layout_contents_and_determinism(self):
        first = self.root / "first.zip"
        second = self.root / "second.zip"
        mods = build_zip(self.manifest, "20261231.1", self.root / "cache-a", first)
        self.assertEqual(len(mods), 2)
        build_zip(self.manifest, "20261231.1", self.root / "cache-b", second)
        self.assertEqual(first.read_bytes(), second.read_bytes())

        with zipfile.ZipFile(first) as archive:
            names = archive.namelist()
            self.assertEqual(sorted(names), ["README.txt", "mods/alpha.jar", "mods/beta.jar"])
            self.assertEqual(archive.read("mods/alpha.jar"), self.files["alpha.jar"])
            self.assertEqual(archive.read("mods/beta.jar"), self.files["beta.jar"])
            readme = archive.read("README.txt").decode("utf-8")
            self.assertIn("20261231.1", readme)
            self.assertIn("可选，已包含", readme)
            self.assertIn("mods/beta.jar", readme)
            for info in archive.infolist():
                self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(info.external_attr >> 16, 0o100644)

    def test_checksum_mismatch_aborts_and_leaves_no_output(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["mods"][0]["sha512"] = "0" * 128
        output = self.root / "bad.zip"
        with self.assertRaises(ChecksumError):
            build_zip(manifest, "20261231", self.root / "cache-bad", output)
        self.assertFalse(output.exists())
        self.assertFalse(list((self.root / "cache-bad").glob("*.part")))

    def test_size_mismatch_aborts(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["mods"][0]["size"] += 1
        with self.assertRaises(ChecksumError):
            build_zip(manifest, "20261231", self.root / "cache-size", self.root / "bad-size.zip")

    def test_manifest_rejects_path_traversal_filename(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["mods"][0]["filename"] = "../alpha.jar"
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_manifest_rejects_bad_version(self):
        with self.assertRaises(ValueError):
            build_zip(self.manifest, "latest", self.root / "cache-version", self.root / "bad-version.zip")


if __name__ == "__main__":
    unittest.main()
