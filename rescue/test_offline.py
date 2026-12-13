import json
import tempfile
import unittest
from pathlib import Path

from app import App
import offline

DATA = Path(__file__).resolve().parent.parent / "data"


class OfflineDeskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = App(DATA, Path(self.tmp.name) / "state.json")

    def test_snapshot_is_portable_and_excludes_tokens(self):
        desk = offline.snapshot(self.app.view())
        self.assertEqual(desk["format"], "claimfresh_offline_v1")
        self.assertEqual(desk["day"], "2026-12-11")
        self.assertTrue(desk["offers"])
        self.assertNotIn("token", json.dumps(desk))
        self.assertTrue(all("offline_editable" in offer for offer in desk["offers"]))

    def test_single_file_has_no_external_dependencies(self):
        target = Path(self.tmp.name) / "desk.html"
        offline.write(self.app.view(), target)
        page = target.read_text()
        self.assertTrue(page.startswith("<!doctype html>"))
        self.assertIn("claimfresh_decisions_v1", page)
        self.assertNotIn("fetch(", page)
        self.assertNotIn('src="', page)

    def test_data_cannot_close_script(self):
        page = offline.render({"title_day": "x", "day": "x", "created": "x",
                               "offers": [], "checks": [], "notice": "</script><x>"})
        self.assertEqual(page.count("</script>"), 2)
        self.assertIn("<\\/script>", page)

    def test_offline_desk_requires_recording_a_manual_send(self):
        desk = offline.snapshot(self.app.view())
        self.assertTrue(all(offer["status"] == "draft" for offer in desk["offers"]))
        target = Path(self.tmp.name) / "desk.html"
        offline.write(self.app.view(), target)
        page = target.read_text()
        self.assertIn("Record manual send", page)
        self.assertIn("It cannot send or reserve food", page)


if __name__ == "__main__":
    unittest.main()
