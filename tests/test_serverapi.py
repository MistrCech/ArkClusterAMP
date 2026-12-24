"""Volba AsaApiLoader / ciste exe (serverapi) - python3 -m unittest discover -s tests"""
import hashlib
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "supervisor"))
import serverapi  # noqa: E402


class ChooseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.exe = self.dir / "ArkAscendedServer.exe"
        self.exe.write_bytes(b"hra")
        self.digest = hashlib.sha256(b"hra").hexdigest()
        self.asked = []

    def tearDown(self):
        self.tmp.cleanup()

    def choose(self, *available):
        def exists(url):
            self.asked.append(url)
            return any(url.startswith(a) for a in available)
        return serverapi.choose_binary(self.exe, exists)

    def loader(self, urls=None):
        (self.dir / "AsaApiLoader.exe").write_bytes(b"x")
        if urls:
            (self.dir / "config.json").write_text(json.dumps({"settings": {"AutomaticCacheDownload": {
                "DownloadCacheURL": urls[0], "DownloadCacheURLs": urls}}}))

    def cache(self, digest, folder="generations/g", files=True):
        root = self.dir / "ArkApi" / "Cache"
        (root / folder).mkdir(parents=True)
        (root / "cached_key.cache").write_text(json.dumps(
            {"version": 1, "executable_hash": digest, "last_modified": "", "cache_directory": folder}))
        for name in ("cached_offsets.cache", "cached_bitfields.cache"):
            (root / folder / name).write_bytes(b"d" if files else b"")

    def test_not_installed_no_network(self):
        self.assertEqual(self.choose("https://"), (self.exe, None))
        self.assertEqual(self.asked, [])

    def test_remote_second_cdn(self):
        self.loader(["https://a/c", "https://b/c/"])
        self.assertEqual(self.choose("https://b/")[0].name, "AsaApiLoader.exe")
        self.assertEqual(self.asked, [f"https://a/c/{self.digest}.zip", f"https://b/c/{self.digest}.zip"])

    def test_nothing_published_runs_plain(self):
        self.loader()
        binary, note = self.choose()
        self.assertEqual(binary, self.exe)
        self.assertIn("BEZ pluginu", note)
        self.assertEqual(len(self.asked), 3)

    def test_local_cache_needs_no_network(self):
        self.loader()
        self.cache(self.digest)
        self.assertEqual(self.choose()[0].name, "AsaApiLoader.exe")
        self.assertEqual(self.asked, [])

    def test_local_cache_of_old_build_or_empty(self):
        self.loader()
        self.cache("0" * 64)
        self.assertEqual(self.choose()[0], self.exe)
        self.cache(self.digest, "generations/h", files=False)
        self.assertEqual(self.choose()[0], self.exe)

    def test_new_exe_is_rehashed(self):
        self.loader()
        self.choose()
        self.exe.write_bytes(b"nova verze")
        self.asked.clear()
        self.choose()
        self.assertIn(hashlib.sha256(b"nova verze").hexdigest(), self.asked[0])

    def test_stuck_build_runs_plain_until_exe_changes(self):
        self.loader()
        stuck = serverapi.fingerprint(self.exe)
        self.assertEqual(serverapi.choose_binary(self.exe, lambda url: True, stuck)[0], self.exe)
        self.exe.write_bytes(b"nova verze")
        self.assertNotEqual(serverapi.choose_binary(self.exe, lambda url: True, stuck)[0], self.exe)


class RemoteTest(unittest.TestCase):
    def check(self, status, length):
        reply = mock.MagicMock(status=status, headers={} if length is None else {"Content-Length": str(length)})
        reply.__enter__.return_value = reply
        with mock.patch.object(serverapi.urllib.request, "urlopen", return_value=reply):
            return serverapi.remote_cache_exists("https://a/x.zip")

    def test_only_a_real_archive_counts(self):
        self.assertTrue(self.check(200, 23463705))
        self.assertFalse(self.check(200, None))
        self.assertFalse(self.check(200, 5000))


if __name__ == "__main__":
    unittest.main()
