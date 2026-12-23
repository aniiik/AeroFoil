import os
import tempfile
import time
import unittest

import app.downloads.manager as downloads_manager
from app.settings import _normalize_download_settings


def _touch(path, age_seconds=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(b"x")
    if age_seconds:
        stamp = time.time() - age_seconds
        os.utime(path, (stamp, stamp))


class UnpackerrSettingsTests(unittest.TestCase):
    def test_defaults_disable_unpackerr(self):
        torrent = _normalize_download_settings({})["torrent_client"]
        self.assertFalse(torrent["wait_for_unpackerr"])
        self.assertEqual(torrent["unpackerr_timeout_minutes"], 60)
        self.assertEqual(torrent["unpackerr_output_suffix"], "_unpackerred")

    def test_invalid_values_are_normalized(self):
        torrent = _normalize_download_settings({
            "torrent_client": {
                "wait_for_unpackerr": True,
                "unpackerr_timeout_minutes": 0,
                "unpackerr_output_suffix": "../bad",
            }
        })["torrent_client"]
        self.assertTrue(torrent["wait_for_unpackerr"])
        self.assertEqual(torrent["unpackerr_timeout_minutes"], 1)
        self.assertEqual(torrent["unpackerr_output_suffix"], "_unpackerred")


class PrepareUnpackerrImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = {"wait_for_unpackerr": True, "unpackerr_timeout_minutes": 60}

    def _path(self, *parts):
        return os.path.join(self.tmp.name, *parts)

    def test_archive_only_download_waits(self):
        _touch(self._path("Game", "game.rar"), age_seconds=600)
        info = {}
        item = {"path": self._path("Game"), "hash": "abc"}
        result, waiting = downloads_manager._prepare_unpackerr_import(info, item, self.cfg)
        self.assertTrue(waiting)
        self.assertEqual(info["state"], "waiting_for_extraction")
        self.assertIn("unpackerr_wait_since", info)

    def test_settled_extracted_output_is_used(self):
        _touch(self._path("Game", "game.rar"), age_seconds=600)
        _touch(self._path("Game_unpackerred", "game.nsp"), age_seconds=600)
        info = {"state": "waiting_for_extraction", "unpackerr_wait_since": time.time()}
        item = {"path": self._path("Game"), "hash": "abc"}
        result, waiting = downloads_manager._prepare_unpackerr_import(info, item, self.cfg)
        self.assertFalse(waiting)
        self.assertEqual(result["path"], self._path("Game_unpackerred"))
        self.assertEqual(result["hash"], "abc")
        self.assertNotIn("unpackerr_wait_since", info)
        self.assertEqual(info["state"], "queued")

    def test_fresh_extracted_output_keeps_waiting(self):
        _touch(self._path("Game", "game.rar"), age_seconds=600)
        _touch(self._path("Game_unpackerred", "game.nsp"))
        info = {}
        item = {"path": self._path("Game")}
        _, waiting = downloads_manager._prepare_unpackerr_import(info, item, self.cfg)
        self.assertTrue(waiting)

    def test_extraction_log_marks_output_as_settled(self):
        _touch(self._path("Game", "game.rar"), age_seconds=600)
        _touch(self._path("Game_unpackerred", "game.nsp"))
        _touch(self._path("Game_unpackerred", "_unpackerred.game.rar.txt"))
        item = {"path": self._path("Game")}
        result, waiting = downloads_manager._prepare_unpackerr_import({}, item, self.cfg)
        self.assertFalse(waiting)
        self.assertEqual(result["path"], self._path("Game_unpackerred"))

    def test_move_back_output_inside_download_folder(self):
        _touch(self._path("Game", "game.rar"), age_seconds=600)
        _touch(self._path("Game", "game.nsp"), age_seconds=600)
        item = {"path": self._path("Game")}
        result, waiting = downloads_manager._prepare_unpackerr_import({}, item, self.cfg)
        self.assertFalse(waiting)
        self.assertEqual(result["path"], self._path("Game"))

    def test_download_without_archives_is_untouched(self):
        _touch(self._path("Game", "game.nsp"))
        item = {"path": self._path("Game")}
        result, waiting = downloads_manager._prepare_unpackerr_import({}, item, self.cfg)
        self.assertFalse(waiting)
        self.assertIs(result, item)

    def test_timeout_marks_download_stuck(self):
        _touch(self._path("Game", "game.rar"), age_seconds=600)
        info = {"unpackerr_wait_since": time.time() - 7200}
        item = {"path": self._path("Game")}
        _, waiting = downloads_manager._prepare_unpackerr_import(info, item, self.cfg)
        self.assertTrue(waiting)
        self.assertEqual(info["state"], "stuck")
        self.assertIn("Unpackerr", info["state_reason"])


if __name__ == "__main__":
    unittest.main()
