"""Profile data and provenance. Packaged entries are index metadata only."""

import json, re, sqlite3
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent
REGION = "Region RP · Балтийский (№2)"
VERSION = "1.1.0"
KINDS = {
    "law": "Законодательство",
    "rules": "Правила проекта",
    "org": "Уставы",
    "personal": "Личное",
    "note": "Заметки",
}


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False)


def setting(db, key, default=""):
    r = db.execute("select value from settings where key=?", (key,)).fetchone()
    return r[0] if r else default


def open_db(dest):
    db = sqlite3.connect(dest, timeout=10)
    db.row_factory = sqlite3.Row
    if db.execute("pragma user_version").fetchone()[0] == 10:
        return db
    with db:
        db.execute("begin immediate")
        for sql in [
            """create table if not exists notes(id integer primary key,title text,tag text,body text,star integer default 0,arch integer default 0,
        project text default '',kind text default 'note',origin text default '',ref text default '',code text default '',link text default '')""",
            "create table if not exists settings(key text primary key,value text)",
            "create table if not exists projects(name text primary key)",
            """create table sources(id integer primary key, project text, kind text, name text, url text, role text,
        checked text default '', error text default '', missing text default '', unique(project,url))""",
            """create table history(id integer primary key,src integer,stamp text,summary text,snapshot text)""",
            "create index hist on history(src,id)",
            "create table chats(id integer primary key, project text,stamp text,question text,answer text)",
            "create table tools(id integer primary key,project text,type text,name text,body text,seconds integer,deadline real default 0)",
            'create table extras(note integer primary key,summary text default "", synonyms text default "")',
        ]:
            db.execute(sql)
        for field in (
            "src integer",
            "uid text",
            "autoarch integer default 0",
            'stamp text default ""',
            'article text default ""',
            'point text default ""',
            'sub text default ""',
            'hint text default ""',
        ):
            db.execute("alter table notes add column " + field)
        db.execute("create unique index position on notes(src,uid)")
        db.execute("create index profile on notes(project,kind,arch)")
        db.executemany("insert or ignore into projects values(?)", [(REGION,), ("Личный",)])
        db.execute("update notes set project='Личный' where project=''")
        db.execute("delete from notes where origin like 'FIB.ahk  11.2  ·  %' and code<>''")
        db.execute(
            "delete from projects where name=? and not exists(select 1 from notes where project=projects.name)",
            ("Memphis · архив",),
        )
        if not db.execute("select 1 from projects where name=?", (setting(db, "project"),)).fetchone():
            db.executemany("replace into settings values(?,?)", [("project", REGION), ("mode", "all")])
        if setting(db, "voiceFixes"):
            db.execute(
                "insert or ignore into settings values(?,?)", ("voiceFixes:Личный", setting(db, "voiceFixes"))
            )
        seed(db)
        db.execute("pragma user_version=10")
    return db


def source(db, project, kind, name, url, role):
    db.execute(
        "insert or ignore into sources(project,kind,name,url,role) values(?,?,?,?,?)",
        (project, kind, name, url, role),
    )
    return db.execute("select id from sources where project=? and url=?", (project, url)).fetchone()[0]


def refname(a, p, s):
    return " ".join(v for v in ("ст. " + a if a else "", "§" + p if p else "", s) if v)


def identity(a, p, s):
    return "|".join((a, p, s.rstrip(".)")))


def seed(db):
    data = json.loads((BASE / "region.json").read_text("utf8"))
    docs = data["docs"]
    for i, d in enumerate(docs):
        k = "law" if i < 22 else "rules" if i < 38 else "org"
        tag = d["code"] + " · " + d["title"]
        urls = {"1": d["url"], **d.get("posts", {})}
        ids = {n: source(db, REGION, k, tag, url, "index") for n, url in urls.items()}
        for name in ("history", "external"):
            if d.get(name):
                source(
                    db,
                    REGION,
                    k,
                    tag + (" · Поправка" if name == "history" else " · Google Docs"),
                    d[name],
                    name,
                )

        def add(post, uid, title, a, p, s, body):
            url = urls[str(post)]
            hint = body
            if i == 36 and p == "1.20":
                hint = (
                    "⚠ Расхождение в §1.20\n26.12.2026  ·  Основной текст — Demorgan 240 минут / Warn.\n"
                    "23.10.2026  ·  Поправка, «Стало» — Demorgan 240 минут / Warm / Ban 3–30 дней.\n"
                    "Сверьте обе редакции. Написание Warm сохранено.\n" + d["history"] + "\n\n" + hint
                )
            db.execute(
                """insert into notes(project,kind,src,uid,tag,title,ref,article,point,sub,body,hint,origin,code,link,stamp)
            values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    REGION,
                    k,
                    ids[str(post)],
                    uid,
                    tag,
                    title,
                    (d["code"] + " " + refname(a, p, s)).strip(),
                    a,
                    p,
                    s,
                    hint,
                    hint,
                    d["date"],
                    "index",
                    url,
                    "2026-12-31",
                ),
            )

        add(
            1,
            "doc",
            d["title"],
            "",
            "",
            "",
            d["description"]
            + "\n\n"
            + d["date"]
            + "".join(
                "\n\n" + x + "  ·  " + d[key]
                for key, x in [("external", "Документ организации"), ("history", "История изменений")]
                if d.get(key)
            ),
        )
        seen = set()
        for j, a, p, s, title, tags, post in data["rows"]:
            if j != i:
                continue
            uid = identity(a, p, s)
            while (post, uid) in seen:
                uid += "#"
            seen.add((post, uid))
            add(
                post,
                uid,
                title or refname(a, p, s),
                a,
                p,
                s,
                ("Темы  ·  " + tags + "\n\n" if tags else "")
                + "В указателе нет полного текста. Откройте источник или проверьте актуальность.",
            )
