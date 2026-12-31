import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.release_version import next_version, today_release_date  # noqa: E402


class ReleaseVersionTests(unittest.TestCase):
    def test_first_release_of_day_has_no_suffix(self):
        self.assertEqual(next_version(["v20261230", "v20261231.old"], "20261231"), "20261231")

    def test_second_release_of_day_appends_dot_one(self):
        self.assertEqual(next_version(["v20261231"], "20261231"), "20261231.1")

    def test_uses_max_suffix_instead_of_count(self):
        tags = ["v20261231", "v20261231.1", "v20261231.3", "v20261231.2"]
        self.assertEqual(next_version(tags, "20261231"), "20261231.4")
        self.assertEqual(next_version(["v20261231.2"], "20261231"), "20261231.3")

    def test_ignores_other_dates_and_malformed_tags(self):
        tags = ["v20261230", "v20261231-rc1", "v20261231.1foo", "release", "v20270101.5"]
        self.assertEqual(next_version(tags, "20261231"), "20261231")

    def test_rejects_invalid_base_date(self):
        with self.assertRaises(ValueError):
            next_version([], "20261340")
        with self.assertRaises(ValueError):
            next_version([], "2026-12-31")

    def test_day_boundary_uses_release_timezone(self):
        moment = datetime(2026, 12, 31, 17, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(today_release_date("Asia/Shanghai", moment), "20270101")
        self.assertEqual(today_release_date("UTC", moment), "20261231")


if __name__ == "__main__":
    unittest.main()
