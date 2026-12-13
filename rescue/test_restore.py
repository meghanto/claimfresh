import tempfile
import unittest
from pathlib import Path

import refresh
from app import App


DATA = Path(__file__).resolve().parents[1] / "data"


def upload_body(app):
    files = []
    for spec in refresh.SPECS:
        files.append({"name": spec.filename, "text": (DATA / spec.filename).read_text()})
    return {"version": app.state["version"], "files": files}


class RestoreSampleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = App(DATA, Path(self.temp.name) / "state.json")
        body = upload_body(self.app)
        preview = refresh.update_plan(self.app, body)
        refresh.update_plan(self.app, {**body, "token": preview["token"]}, apply=True)
        self.assertNotEqual(self.app.data_dir, DATA)

    def test_restore_uses_reviewed_preview_and_reverts_to_original_folder(self):
        preview = refresh.update_plan(self.app, {"version": self.app.state["version"], "restore_sample": True})
        self.assertTrue(preview["token"])
        self.assertIn("bundled sample", preview["changes"][-1])
        refresh.update_plan(self.app, {"version": self.app.state["version"], "restore_sample": True,
                                       "token": preview["token"]}, apply=True)
        self.assertEqual(self.app.data_dir, DATA)
        self.assertNotIn("snapshot", self.app.state)
        restarted = App(DATA, self.app.state_path)
        self.assertEqual(restarted.data_dir, DATA)

    def test_restore_token_is_bound_to_the_current_version(self):
        body = {"version": self.app.state["version"], "restore_sample": True}
        preview = refresh.update_plan(self.app, body)
        self.app.add_incoming({"item": "Bread", "storage": "Dry", "cases": 1})
        with self.assertRaisesRegex(refresh.RefreshError, "plan changed"):
            refresh.update_plan(self.app, {**body, "token": preview["token"]}, apply=True)
