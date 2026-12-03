"""Tests for the guided mode, backups and plain-language errors, with a fake EVO 8.

Audient firmware is not in this repository. Point EVO8_FW_DIR at a folder holding Audient's stock files
(evo8-firmware-v1_4_7.bin and evo8_UPGRADE_firmware_v1_4_10.img); tests that need them skip otherwise.
Run: python -m unittest discover -s tests
"""
import builtins
import io
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import evo8fw  # noqa: E402
import evo8split  # noqa: E402

FW = os.environ.get("EVO8_FW_DIR", "")


def fw(name):
    path = os.path.join(FW, name)
    if not os.path.exists(path):
        raise unittest.SkipTest(f"{name} not available (set EVO8_FW_DIR)")
    return evo8fw.unwrap(evo8split.read_bytes(path))


class FakeEvo:
    """Stands in for tusbaudio: one EVO 8 holding `image`."""

    class EvoError(Exception):
        def __init__(self, message, code=None):
            super().__init__(message)
            self.code = code

    BUSY = "The EVO 8 did not answer the firmware request. Close the EVO app and try again."

    def __init__(self, image, fail_read=False):
        self.image, self.fail_read, self.writes = image, fail_read, []

    def module(self):
        m = types.ModuleType("tusbaudio")
        m.EvoError = self.EvoError
        m.Api = lambda: object()
        m.evo_app_running = lambda: False
        m.close_evo_app = lambda: True
        m.find_evo8 = lambda api: 0x0147

        def read_firmware(api, report=print):
            if self.fail_read:
                raise self.EvoError(self.BUSY, 0xEE000047)
            return self.image

        def write_firmware(api, image, report=print):
            self.writes.append(image)
            self.image = image

        m.read_firmware, m.write_firmware = read_firmware, write_firmware
        return m


class GuidedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_dir = evo8split.BACKUP_DIR
        evo8split.BACKUP_DIR = self.tmp.name
        self.old_input = builtins.input

    def tearDown(self):
        evo8split.BACKUP_DIR = self.old_dir
        builtins.input = self.old_input
        sys.modules.pop("tusbaudio", None)
        self.tmp.cleanup()

    def run_guided(self, evo, answers):
        sys.modules["tusbaudio"] = evo.module()
        answers = list(answers)
        builtins.input = lambda prompt="": answers.pop(0) if answers else ""
        out = io.StringIO()
        with redirect_stdout(out):
            try:
                evo8split.guided()
            except Exception as e:
                evo8split.report_error(e)
        return out.getvalue()

    def test_stock_to_split_with_backup(self):
        stock = fw("evo8-firmware-v1_4_7.bin")
        evo = FakeEvo(stock)
        text = self.run_guided(evo, ["YES"])
        self.assertEqual(evo.image, evo8fw.make_split(stock)[1])
        backups = os.listdir(self.tmp.name)
        self.assertEqual(len(backups), 1)
        self.assertIn("v1.4.7-stock", backups[0])
        self.assertEqual(evo8split.read_bytes(os.path.join(self.tmp.name, backups[0])), stock)
        self.assertIn("Output 3 plays USB 3.", text)
        self.assertNotIn("<-", text)

    def test_enter_changes_nothing(self):
        stock = fw("evo8-firmware-v1_4_7.bin")
        evo = FakeEvo(stock)
        text = self.run_guided(evo, [""])
        self.assertEqual(evo.writes, [])
        self.assertIn("Nothing was changed", text)

    def test_untested_version_needs_its_own_word(self):
        stock = fw("evo8_UPGRADE_firmware_v1_4_10.img")
        evo = FakeEvo(stock)
        self.run_guided(evo, ["YES"])
        self.assertEqual(evo.writes, [])
        self.run_guided(evo, ["UNTESTED"])
        self.assertEqual(evo.image, evo8fw.make_split(stock)[1])

    def test_restore_from_saved_backup(self):
        stock = fw("evo8-firmware-v1_4_7.bin")
        evo = FakeEvo(stock)
        self.run_guided(evo, ["YES"])
        text = self.run_guided(evo, ["RESTORE"])
        self.assertEqual(evo.image, stock)
        self.assertIn("already has the split", text)

    def test_second_run_reuses_backup_and_never_overwrites(self):
        stock = fw("evo8-firmware-v1_4_7.bin")
        self.run_guided(FakeEvo(stock), [""])
        self.run_guided(FakeEvo(stock), [""])
        self.assertEqual(len(os.listdir(self.tmp.name)), 1)
        path = os.path.join(self.tmp.name, "mine.bin")
        evo8split.save_backup(b"first", path)
        with self.assertRaises(evo8split.Stop):
            evo8split.save_backup(b"second", path)
        self.assertEqual(evo8split.read_bytes(path), b"first")

    def test_restore_without_backup_downloads_from_audient(self):
        stock = fw("evo8-firmware-v1_4_7.bin")
        split = evo8fw.make_split(stock)[1]
        catalog = ('{"products":[{"slug":"evo8","components":[{"releases":'
                   '[{"version":"v1.4.7","binary":{"url":"https://example.invalid/fw.bin"}}]}]}]}').encode()
        old = evo8split._get
        evo8split._get = lambda url: catalog if url == evo8split.CATALOG else stock
        try:
            evo = FakeEvo(split)
            text = self.run_guided(evo, ["RESTORE"])
        finally:
            evo8split._get = old
        self.assertEqual(evo.image, stock)
        self.assertIn("Downloading and checking Audient's stock firmware", text)

    def test_download_rejects_wrong_file(self):
        catalog = ('{"products":[{"slug":"evo8","components":[{"releases":'
                   '[{"version":"v1.4.7","binary":{"url":"x"}}]}]}]}').encode()
        with self.assertRaises(evo8split.Stop):
            evo8split.download_stock("1.4.7", fetch=lambda url: catalog if url == evo8split.CATALOG else b"junk")
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_unsupported_version_gives_next_step(self):
        old = fw("evo8-firmware-v1_4_6.bin")
        evo = FakeEvo(old)
        text = self.run_guided(evo, ["YES"])
        self.assertEqual(evo.writes, [])
        self.assertIn("update the EVO 8 to 1.4.7 or 1.4.12", text)

    def test_errors_are_plain(self):
        evo = FakeEvo(b"", fail_read=True)
        text = self.run_guided(evo, [])
        self.assertIn("Close the EVO app", text)
        self.assertNotIn("0xee", text.lower())


if __name__ == "__main__":
    unittest.main()
