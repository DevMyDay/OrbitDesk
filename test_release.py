import base64, hashlib, io, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from threading import Event
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import catalog, sources, forum, updater
from library import Index


class SectionTests(unittest.TestCase):
    def setUp(self):
        self.db = catalog.open_db(":memory:")
        self.addCleanup(self.db.close)
        self.base = "https://forum.example"
        self.root = self.base + "/forums/laws.1/"
        self.child = self.base + "/forums/rules.2/"
        self.next = self.root + "page-2"
        self.topic = self.base + "/threads/criminal.13/"
        self.pages = {
            self.root: '<h1>Законодательство</h1><h3 class="node-title"><a href="/forums/rules.2/">Правила</a></h3>'
            '<div class="structItem-title"><a href="?prefix_id=7">Важно</a><a href="/threads/criminal.13/">Уголовный кодекс</a></div>'
            '<a rel="next" href="page-2">Далее</a>',
            self.child: '<div class="node-title"><a href="/forums/laws.1/">Назад</a></div>'
            '<div class="structItem-title"><a href="/threads/test.20/">Правила</a><a href="/threads/complaints.1/">Жалобы</a></div>',
            self.next: '<div class="structItem-title"><a href="/threads/renamed.13/unread">УК</a>'
            '<a href="https://another.example/threads/external.1/">Внешняя</a>'
            '<a href="/threads/administrative.15/">КоАП</a></div>',
            self.topic: "<article>Статья 1. Первый пример</article>",
            self.base + "/threads/test.20/": "<article>1.1 Первый пункт</article>",
            self.base + "/threads/administrative.15/": "<article>Статья 1. Другой пример</article>",
        }
        with self.db:
            self.id = catalog.source(self.db, "test", "law", "Обзор", self.root, "catalog")
        self.fetch = patch.object(
            sources, "fetch", side_effect=lambda u: (self.pages[u].encode(), "text/html")
        )
        self.fetch.start()
        self.addCleanup(self.fetch.stop)

    def sync(self):
        return sources.sync(self.db, "test", {self.id})

    def test_subsections_pagination_and_refresh(self):
        first = self.sync()
        self.assertEqual(
            (first.pages, first.documents, first.added, first.duplicates, first.skipped), (3, 3, 3, 1, 1)
        )
        idx = Index(self.db, "test")
        self.assertEqual(len(idx.search("УК 1", "law")), 1)
        self.assertEqual(len(idx.search("КоАП 1", "law")), 1)
        self.assertEqual(len(idx.search("1.1", "rules")), 1)
        self.assertEqual(self.sync().unchanged, 3)
        self.pages[self.topic] = "<article>Статья 1. Новая редакция</article>"
        self.assertEqual(self.sync().changed, 1)
        self.assertEqual(len(Index(self.db, "test").rows), 3)
        self.assertEqual(len(Index(self.db, catalog.REGION).rows), 3322)

    def test_network_partial_and_cancel(self):
        self.sync()
        del self.pages[self.child]
        result = self.sync()
        self.assertTrue(result.errors)
        self.assertEqual(result.documents, 2)
        self.assertEqual(
            self.db.execute("select count(*) from history where src=?", (self.id,)).fetchone()[0], 1
        )
        self.assertEqual(len(Index(self.db, "test").rows), 3)
        self.assertTrue(sources.sync(self.db, "test", cancel=lambda: True).canceled)

    def test_privacy(self):
        for url in ("file:///x", "https://user:pw@example.org", "https://example.org/f?token=abc"):
            self.assertFalse(forum.normalized(url))
        self.assertNotEqual(forum.key(self.topic), forum.key(self.topic + "post-1"))
        self.assertNotEqual(forum.key(self.topic + "post-2"), forum.key(self.topic + "post-1"))


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.content = b"MZtest"
        key = Ed25519PrivateKey.generate()
        change = patch.object(updater, "PUBLIC", key.public_key().public_bytes_raw().hex())
        change.start()
        self.addCleanup(change.stop)
        r = updater.Release("1.12.3", len(self.content), hashlib.sha256(self.content).hexdigest(), "")
        self.data = {
            "draft": False,
            "prerelease": False,
            "tag_name": "v" + r.tag,
            "body": "Changes\nOrbitDesk-Ed25519: " + base64.b64encode(key.sign(r.payload())).decode(),
            "assets": [
                {
                    "size": r.size,
                    "name": "OrbitDesk-" + r.tag + ".exe",
                    "digest": "sha256:" + r.sha,
                    "browser_download_url": r.url,
                }
            ],
        }
        self.r = updater.parse(self.data)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def stage(self, data):
        with patch.object(updater, "get", return_value=io.BytesIO(data)):
            return updater.stage(self.r, self.folder, Event().is_set, lambda msg: None)

    def test_versions_and_channel(self):
        self.assertGreater(updater.version("1.12.3"), updater.version("1.9.9"))
        for bad in ("1.02.3", "1.2.3a", "../1.0", "1.2"):
            with self.assertRaises(ValueError):
                updater.version(bad)
        for field in ("draft", "prerelease"):
            with self.assertRaises(ValueError):
                updater.parse(dict(self.data, **{field: True}))
        self.data["assets"][0]["browser_download_url"] = "https://example.org/bad.exe"
        with self.assertRaises(ValueError):
            updater.parse(self.data)

    def test_signature_and_corrupt_file(self):
        for data in (b"MZ", b"MZxxxx", b"MZtoolong"):
            with self.assertRaises(ValueError):
                self.stage(data)
        self.assertFalse(list(self.folder.iterdir()))
        self.data["assets"][0]["size"] += 1
        with self.assertRaises(ValueError):
            updater.parse(self.data)

    def test_install_backup_and_rollback(self):
        path = self.stage(self.content)
        exe = self.folder / "OrbitDesk.exe"
        exe.write_bytes(b"old")
        previous = updater.digest(exe)
        with patch.object(updater, "spawn", side_effect=OSError):
            with self.assertRaises(OSError):
                updater.replace(path, exe, previous, self.r)
        self.assertEqual(exe.read_bytes(), b"old")
        with patch.object(updater, "spawn") as run:
            updater.replace(path, exe, previous, self.r)
            run.assert_called_once()
        self.assertEqual(exe.with_suffix(".previous").read_bytes(), b"old")
        self.assertEqual(exe.read_bytes(), self.content)
        with self.assertRaises(ValueError):
            updater.replace(path, exe, previous, self.r)
        with self.assertRaises(ValueError):
            updater.launch(path, self.folder / "other.exe", self.r)
