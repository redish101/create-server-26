import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = ROOT / "server" / "scripts" / "entrypoint.sh"


class EntrypointTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.mc = root / "mc"
        (self.mc / "reference").mkdir(parents=True)
        shutil.copy(ROOT / "server" / "config" / "server.properties.reference", self.mc / "reference" / "server.properties.reference")
        shutil.copy(ROOT / "server" / "config" / "user_jvm_args.txt", self.mc / "reference" / "user_jvm_args.txt")
        bundled = self.mc / "libraries" / "net" / "neoforged" / "neoforge" / "21.1.269"
        bundled.mkdir(parents=True)
        (bundled / "unix_args.txt").write_text("-someArg\n", encoding="utf-8")
        self.data = root / "data"
        self.data.mkdir()
        bin_dir = root / "bin"
        bin_dir.mkdir()
        self.java_args_file = root / "java-args.txt"
        self.java_pwd_file = root / "java-pwd.txt"
        fake_java = bin_dir / "java"
        fake_java.write_text(
            "#!/usr/bin/env bash\n"
            "printf '%s\\n' \"$@\" > \"$FAKE_JAVA_ARGS_FILE\"\n"
            "pwd > \"$FAKE_JAVA_PWD_FILE\"\n"
            "exit 0\n",
            encoding="utf-8",
        )
        fake_java.chmod(0o755)
        self.env = {
            "PATH": f"{bin_dir}:/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": str(root),
            "MC_DIR": str(self.mc),
            "DATA_DIR": str(self.data),
            "FAKE_JAVA_ARGS_FILE": str(self.java_args_file),
            "FAKE_JAVA_PWD_FILE": str(self.java_pwd_file),
        }

    def run_entrypoint(self, **extra_env):
        env = {**self.env, **extra_env}
        return subprocess.run(
            ["bash", str(ENTRYPOINT)], env=env, capture_output=True, text=True, check=False
        )

    def test_starts_java_with_defaults_and_properties_overrides(self):
        process = self.run_entrypoint(
            EULA="true",
            MOTD="A & B | C",
            ENABLE_RCON="true",
            RCON_PORT="25575",
            RCON_PASSWORD="p@ss&word|1",
            JVM_OPTS="-Xms4G -Xmx4G -XX:+UseG1GC",
        )
        self.assertEqual(process.returncode, 0, msg=process.stdout + process.stderr)
        self.assertEqual(
            self.java_args_file.read_text(encoding="utf-8").splitlines(),
            ["@user_jvm_args.txt", "@libraries/net/neoforged/neoforge/21.1.269/unix_args.txt", "nogui"],
        )
        self.assertEqual(self.java_pwd_file.read_text(encoding="utf-8").strip(), str(self.mc))
        self.assertEqual(
            (self.data / "user_jvm_args.txt").read_text(encoding="utf-8").splitlines(),
            ["-Xms4G", "-Xmx4G", "-XX:+UseG1GC"],
        )
        properties = (self.data / "server.properties").read_text(encoding="utf-8")
        self.assertIn("motd=A & B | C\n", properties)
        self.assertIn("enable-rcon=true\n", properties)
        self.assertIn("rcon.port=25575\n", properties)
        self.assertIn("rcon.password=p@ss&word|1\n", properties)
        self.assertEqual((self.data / "eula.txt").read_text(encoding="utf-8").strip(), "eula=true")

    def test_default_jvm_args_when_env_missing_and_rcon_defaults_disabled(self):
        process = self.run_entrypoint(EULA="true")
        self.assertEqual(process.returncode, 0, msg=process.stdout + process.stderr)
        self.assertEqual(
            (self.data / "user_jvm_args.txt").read_text(encoding="utf-8").splitlines(),
            [
                "-Xms4G",
                "-Xmx4G",
                "-XX:+UseG1GC",
                "-XX:+DisableExplicitGC",
                "-XX:MaxTenuringThreshold=1",
            ],
        )
        properties = (self.data / "server.properties").read_text(encoding="utf-8")
        self.assertIn("enable-rcon=false\n", properties)
        self.assertIn("motd=Create Server 26 | NeoForge 1.21.1\n", properties)

    def test_refuses_to_start_without_eula_acceptance(self):
        process = self.run_entrypoint(EULA="false")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("EULA", process.stdout + process.stderr)
        self.assertFalse(self.java_args_file.exists())

    def test_enabling_rcon_requires_password(self):
        process = self.run_entrypoint(EULA="true", ENABLE_RCON="true", RCON_PASSWORD="")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("RCON_PASSWORD", process.stdout + process.stderr)
        self.assertFalse(self.java_args_file.exists())

    def test_existing_eula_acceptance_is_reused(self):
        (self.data / "eula.txt").write_text("eula=true\n", encoding="utf-8")
        process = self.run_entrypoint(EULA="false")
        self.assertEqual(process.returncode, 0, msg=process.stdout + process.stderr)
        self.assertTrue(self.java_args_file.exists())


if __name__ == "__main__":
    unittest.main()
