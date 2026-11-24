from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from celstudio.batch import Input
from celstudio.session import EditHistory, read_document, read_image_list, save_image_list


class WorkspaceFiles(unittest.TestCase):
    def test_image_list_round_trips_paths_roots_and_optional_profile(self):
        with TemporaryDirectory() as folder:
            path = Path(folder).resolve() / "sequence.json"
            root = path.parent / "frames"
            inputs = (Input(root / "02.png", root), Input(root / "01.png", root))
            save_image_list(path, inputs)
            raw = read_document(path)
            self.assertNotIn("profile", raw)
            self.assertFalse(Path(raw["images"][0]["path"]).is_absolute())
            self.assertEqual(read_image_list(path, raw), (inputs, None))
            profile = {"settings": {"colors": 9}}
            save_image_list(path, inputs, profile)
            self.assertEqual(read_image_list(path, read_document(path)), (inputs, profile))

    def test_invalid_source_root_is_rejected(self):
        path = Path.cwd() / "sequence.json"
        raw = {"kind": "cell-palette-image-list", "version": 1,
               "images": [{"path": "frames/test.png", "root": "other"}]}
        with self.assertRaises(ValueError):
            read_image_list(path, raw)

    def test_history_groups_slider_edits_and_drops_redo_after_branch(self):
        history = EditHistory("initial")
        with patch("celstudio.session.monotonic", side_effect=[1, 1.2, 2]):
            history.record("first", "slider")
            history.record("second", "slider")
            self.assertEqual(history.step(-1), "initial")
            self.assertEqual(history.step(1), "second")
            self.assertEqual(history.step(-1), "initial")
            history.record("new edit")
        self.assertFalse(history.can_step(1))
        self.assertEqual(history.step(-1), "initial")

