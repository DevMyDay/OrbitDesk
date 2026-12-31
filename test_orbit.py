import json, unittest, sqlite3, tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock
from catalog import *
from library import Index
import sources, intelligence as ai
from toolkit import durations
from vocabulary import process, DEFAULT
from tools_ui import voice_prefix
from corrections import read
from types import SimpleNamespace


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = open_db(":memory:")
        cls.index = Index(cls.db, REGION)

    def test_seed(self):
        rows = list(self.index.rows.values())
        self.assertEqual(len(rows), 3322)
        self.assertEqual(sum(r["uid"] == "doc" for r in rows), 46)
        self.assertEqual(sum(bool(r["article"] and not r["point"] and not r["sub"]) for r in rows), 568)
        self.assertEqual(
            self.db.execute("select count(*) from sources where role='external'").fetchone()[0], 3
        )

    def test_numbers(self):
        for code in ("УК", "КоАП", "ПК", "ГК"):
            rows = [self.index.rows[i] for i in self.index.search(code + " 1", "law")]
            self.assertTrue(rows)
            self.assertTrue(all(r["article"] == "1" and r["tag"].startswith(code + " ") for r in rows))
        rows = [self.index.rows[i] for i in self.index.search("пункт 1.20", "rules")]
        self.assertIn("Warm", rows[0]["body"])
        self.assertEqual(sum(r["tag"].startswith("Поставки") for r in rows), 2)
        self.assertTrue(all(r["point"] == "1.20" for r in rows))
        self.assertFalse(self.index.search("УК 1", "rules"))

    def test_scopes(self):
        with self.db:
            for k in KINDS:
                self.db.execute(
                    "insert into notes(project,kind,title,body,tag,arch,star) values(?,?,?,?,?,?,?)",
                    ("t", k, "test", "test", "group", 0, k == "law"),
                )
            self.db.execute(
                "insert into notes(project,title,body,tag,arch,star) values('t','test','test','group',1,1)"
            )
        idx = Index(self.db, "t")
        for k in [*KINDS, "star", "archive"]:
            self.assertEqual(len(idx.search("test", k)), 1)
        self.assertEqual(len(idx.search("test", "all")), len(KINDS))
        self.assertFalse(Index(self.db, "x").rows)
        self.assertFalse(ai.packet(idx))
        for mode, word in [
            ("archive", "архив"),
            ("law", "законы"),
            ("rules", "правила"),
            ("star", "избранное"),
            ("note", "заметки"),
            ("personal", "личное"),
        ]:
            self.assertEqual(voice_prefix(word + " тест"), ("тест", mode))

    def test_sync(self):
        db = self.db
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "rules.txt"
            f.write_text("1.1 Первый текст\n1.2 Второй\n1.3 Третий", "utf8")
            with db:
                i = source(db, "local", "rules", "test", str(f), "file")

            def update():
                sources.sync(db, "local")
                return {r["point"]: r for r in db.execute("select * from notes where src=?", (i,))}

            row = update()["1.2"]
            with db:
                db.execute("update notes set star=1 where id=?", (row["id"],))
            f.write_text("1.1 Изменение\n1.3 Третий\n1.4 Новый", "utf8")
            self.assertFalse(update()["1.2"]["arch"])
            f.write_text("", "utf8")
            self.assertFalse(update()["1.2"]["arch"])
            self.assertEqual(db.execute("select count(*) from history where src=?", (i,)).fetchone()[0], 2)
            f.write_text("1.1 Изменение\n1.3 Третий\n1.4 Новый", "utf8")
            self.assertTrue(update()["1.2"]["arch"])
            f.write_text("1.1 Текст\n1.2 Восстановление\n1.3 Третий\n1.4 Новый", "utf8")
            self.assertTrue(update()["1.2"]["star"])
            self.assertFalse(update()["1.2"]["arch"])

    def test_html(self):
        html = '<html><body><main><a href="/threads/x.1/">Кодекс</a><a href="/threads/y.2/">Жалоба</a></main></body></html>'
        self.assertEqual(
            len(sources.extract(html.encode(), "text/html", "https://example.test/forums/1", "catalog")), 1
        )
        with self.assertRaises(ValueError):
            sources.public("file:///test")
        with self.assertRaises(ValueError):
            sources.public("http://127.0.0.1/")

    def test_voice(self):
        w = SimpleNamespace(index=self.index, get=lambda k, d: d, project=REGION)
        rules = read(w)
        self.assertEqual(process("эм-вэ-дэ", rules), "МВД")
        self.assertEqual(process("гэ и бэ дэ дэ", rules), "ГИБДД")
        self.assertEqual(process("кстати, я буду дома", rules), "кстати, я буду дома")
        self.assertEqual(process("статья сто двадцать пять", rules), "статья 125")
        self.assertNotEqual(process("эм-вэ-дэ", DEFAULT), "МВД")

    def test_durations(self):
        self.assertEqual(list(durations("срок 30 минут")), [(1800, "срок 30 минут")])
        self.assertFalse(list(durations("от 2 до 3 дней\nсрочно\n3–30 дней")))

    def test_interchange(self):
        i = next(iter(self.index.rows))
        self.assertTrue(ai.validate([dict(id=i, type="summary", text="Аннотация")], self.index))
        for bad in (
            dict(id=i, type="timer", seconds=42, text="test"),
            dict(id=i, type="exec", text="test"),
            dict(id=i, type="summary", text="test", run="bad"),
        ):
            with self.assertRaises(ValueError):
                ai.validate([bad], self.index)

    def test_providers(self):
        refs = [dict(document="test", ref="1.2", url="https://example.test/1", date="2026", content="text")]
        for p in ai.PROVIDERS:
            with patch.object(ai.web, "build_opener") as build:
                reply = build.return_value.open.return_value.__enter__.return_value
                msg = dict(content="OK")
                reply.read.return_value = json.dumps(dict(message=msg, choices=[dict(message=msg)])).encode()
                result = ai.request(p, "https://example.test/v1", "test", "", 7, "test", refs)
                self.assertIn(refs[0]["url"], result)
                self.assertEqual(build.return_value.open.call_args.kwargs["timeout"], 7)
                build.return_value.open.side_effect = TimeoutError()
                with self.assertRaises(TimeoutError):
                    ai.request(p, "https://example.test/v1", "test", "", 7)
        with self.assertRaises(ValueError):
            ai.endpoint("Совместимый", "http://example.test")

    def test_record_limits(self):
        import voice, numpy as np, sounddevice

        for long in (False, True):
            worker = voice.Listen(None, long=long)
            clock = [0]

            class Stream:
                def __init__(self, **kwargs):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    pass

                def read(self, n):
                    clock[0] += 1
                    if clock[0] == 21:
                        worker.stop.set()
                    return np.full((n, 1), 0.1, dtype=np.float32), False

            with patch.object(
                sounddevice, "query_devices", return_value={"default_samplerate": 16000}
            ), patch.object(sounddevice, "InputStream", Stream), patch.object(
                voice.time, "monotonic", side_effect=lambda: clock[0]
            ), patch.object(
                voice, "decode", return_value="OK"
            ) as decode:
                worker.run()
                decode.assert_called_once()
                self.assertEqual(clock[0], 21 if long else 15)

    def test_refresh_error(self):
        db = self.db
        with db:
            i = source(db, "offline", "rules", "test", "https://example.test/", "web")
        sources.apply(db, i, "1.1 Первый текст")
        with patch.object(sources, "fetch", side_effect=TimeoutError("network")):
            sources.sync(db, "offline")
        self.assertIn("network", db.execute("select error from sources where id=?", (i,)).fetchone()[0])
        self.assertEqual(
            db.execute("select snapshot from history where src=?", (i,)).fetchone()[0], "1.1 Первый текст"
        )

    def test_no_context(self):
        with patch.object(ai.web, "build_opener") as op:
            self.assertIn("нет", ai.request("OpenAI", "", "", "", 8, "test", []))
            op.assert_not_called()


if __name__ == "__main__":
    unittest.main()
