"""Read-only downloads, separate parsing and transactional application of successful snapshots."""

import io, re, json, zipfile, ipaddress, socket, hashlib, urllib.request as web
from urllib.parse import urlsplit, urljoin
from pathlib import Path
from xml.etree import ElementTree
from bs4 import BeautifulSoup
from catalog import source, now, dump, identity, refname, REGION

LIMIT = 8 * 1024 * 1024
EXCLUDE = re.compile(
    r"жалоб|обжаловани[ея] наказан|заявк|заявлени[ея] на|анкеты|личные дела|жаловаться|zhalob|complaint|reports?[-./]|zayavk|appeals?",
    re.I,
)


def public(url):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None or EXCLUDE.search(url):
        raise ValueError("Нужен публичный HTTP(S) адрес документа без авторизации")
    for addr in socket.getaddrinfo(u.hostname, u.port or 443):
        if not ipaddress.ip_address(addr[4][0]).is_global:
            raise ValueError("Локальные сетевые адреса отключены")
    return url


class Redirect(web.HTTPRedirectHandler):
    def redirect_request(self, r, fp, code, msg, h, new):
        return super().redirect_request(r, fp, code, msg, h, public(new))


def fetch(url):
    if urlsplit(url).hostname == "docs.google.com":
        match = re.match(r"https://docs.google.com/document/d/([\w-]+)", url)
        if not match:
            raise ValueError("Нужна ссылка на Google Документ")
        url = match[0] + "/export?format=txt"
    req = web.Request(public(url), headers={"User-Agent": "OrbitDesk/1.0 (desktop reference)"})
    with web.build_opener(Redirect).open(req, timeout=12) as res:
        if res.status != 200:
            raise ValueError("Неполный ответ")
        data = res.read(LIMIT + 1)
        if len(data) > LIMIT or len(data) != int(res.headers.get("Content-Length", len(data))):
            raise ValueError("Размер ответа не подтверждён или больше 8 МБ")
        return data, res.headers.get_content_type()


def decode(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeError:
        return data.decode("cp1251")


def extract(data, mime, url, role):
    if data.startswith(b"%PDF"):
        from pypdf import PdfReader

        return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)
    if data.startswith(b"PK"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size > LIMIT:
                raise ValueError("Слишком большой DOCX")
            doc = ElementTree.fromstring(z.read("word/document.xml"))
            return "\n".join("".join(i.itertext()) for i in doc.iter() if i.tag.endswith("}p"))
    text = decode(data)
    if "\0" in text:
        raise ValueError("Неподдерживаемый тип файла")
    if "html" not in mime and not re.search(r"<(html|body|article|main|p)\b", text, re.I):
        return text
    soup = BeautifulSoup(text, "html.parser")
    if soup.select_one('form[action*="captcha"],#challenge-form') or "/login" in url:
        raise ValueError("Страница недоступна")
    if role == "catalog":
        links = {}
        for a in soup.select(".structItem-title a[href], main a[href], article a[href], body > a[href]"):
            link = urljoin(url, a["href"]).split("#")[0]
            title = a.get_text(" ", strip=True)
            if (
                not title
                or EXCLUDE.search(title + " " + link)
                or urlsplit(link).netloc != urlsplit(url).netloc
            ):
                continue
            if "/forums/" in url or "/categories/" in url:
                if "/threads/" not in link or re.search("/(post-|page-|latest|unread)", link):
                    continue
            if link != url:
                links[link] = title[:160]
        if not links or len(links) > 200:
            raise ValueError("Нужно от 1 до 200 ссылок на темы")
        return links
    post = re.search(r"/post-(\d+)", url)
    if post:
        body = soup.select_one('article[data-content="post-' + post[1] + '"] .bbWrapper')
    elif soup.select_one(".message-body") or "forum.regionrp.com" in url:
        body = soup.select_one("article.message .message-body .bbWrapper")
    else:
        body = soup.select_one("article,main") or soup.body
    if not body or (soup.title and EXCLUDE.search(soup.title.get_text())):
        raise ValueError("Официальный текст не найден")
    for x in body.select(
        "blockquote,script,style,footer,nav,form,aside,.signature,.message-signature,.username,.bbCodeBlock--quote"
    ):
        x.decompose()
    for x in body.select("br"):
        x.replace_with("\n")
    for ol in body.select("ol"):
        start = int(ol.get("start", 1))
        for n, li in enumerate(ol.find_all("li", recursive=False), start):
            li.insert(0, str(n) + ". ")
    for x in body.select("p,li,div,h1,h2,h3,tr"):
        x.insert_before("\n")
        x.insert_after("\n")
    return body.get_text("", strip=False)


def read_source(row):
    url = row["url"]
    if row["role"] == "file":
        path = Path(url)
        if path.stat().st_size > LIMIT:
            raise ValueError("Файл больше 8 МБ")
        data, mime = path.read_bytes(), path.suffix.lower()
    else:
        data, mime = fetch(url)
    raw = extract(data, mime, url, row["role"])
    if row["role"] == "catalog":
        if not isinstance(raw, dict):
            raise ValueError("Нет каталога HTML")
        return raw
    if row["role"] == "external" and mime != "text/plain":
        raise ValueError("Нет текста Google Docs")
    lines = [" ".join(l.split()) for l in raw.replace("\u200b", "").splitlines() if l.strip()]
    if row["role"] != "file":
        lines = [
            l
            for l in lines
            if not re.search(
                r"@[\w.]|(?:\+7|8)[ ()\d-]{10,16}\b|discord\.gg|[A-Za-z]+_[A-Za-z]+|(?:генерал-полковник|[гГ]лавный врач ЦГБ|[нН]ачальник УГИБДД)\s+.*[А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+\s*$|(?:подписал|автор|утвердил|никнейм)\s*[:—]",
                l,
                re.I,
            )
        ]
    text = "\n".join(lines)
    if (
        not text
        or len(text) > LIMIT
        or re.search(
            "(?i)just a moment|access denied|войдите для просмотра|страница не найдена|ошибка 404", text
        )
    ):
        raise ValueError("Нет доступного текста")
    if row["role"] in ("index", "external", "history") and len(text) < 75:
        raise ValueError("Неполная публикация")
    return text


NUM = re.compile(r"^(?:(статья|ст\.|пункт|правило|§)\s*)?(\d+(?:\.\d+)*)(?=[.)\s:]|$)([.)]?)", re.I)


def parse_text(text, known=()):
    blocks = []
    a = p = ""
    appendix = False
    matched = set()
    for line in text.splitlines():
        if re.fullmatch(r"\d{1,2} [а-я]+ \d{4} года", line, re.I):
            continue
        if line.upper().startswith("ПРИЛОЖЕНИЕ №"):
            a = p = ""
        if line.startswith("Применение пунктов "):
            appendix = True
        m = NUM.match(line)
        letter = re.match(r"^([а-яёa-z])\)\s+", line, re.I)
        if letter and (a or p):
            sub = letter[1] + ")"
            blocks.append([identity(a, p, sub), a, p, sub, line])
        elif m:
            label, num, end = m.groups()
            sub = ""
            if label and label.lower().startswith("ст"):
                a, p = num, ""
                appendix = False
            elif appendix and num.isdecimal():
                p, sub = "", num + "."
            elif (
                num.isdecimal()
                and not label
                and identity(a, p, num) in known
                and identity(a, p, num) not in matched
            ):
                sub = num + (end or ".")
            elif end == ")" and identity(a, num, "") not in known and p:
                sub = num + ")"
            elif len(num) == 4 and line[len(num) :].strip().lower().startswith("год"):
                continue
            else:
                p = num
            matched.add(identity(a, p, sub))
            blocks.append([identity(a, p, sub), a, p, sub, line])
        elif line.startswith("#") or not blocks:
            blocks.append(["text" + str(len(blocks)), "", "", "", line])
        else:
            blocks[-1][-1] += "\n" + line
    seen = {}
    for key, a, p, s, body in blocks:
        while key in seen:
            key += "#"
        seen[key] = (a, p, s, body)
    return seen


def apply(db, src, text):
    row = db.execute("select * from sources where id=?", (src,)).fetchone()
    stamp = now()
    prev = db.execute("select snapshot from history where src=? order by id desc limit 1", (src,)).fetchone()
    if isinstance(text, dict):
        text = dump(text)
    if prev and prev[0] == text and not row["missing"]:
        with db:
            db.execute("update sources set checked=?,error='' where id=?", (stamp, src))
        return "Без изменений"
    role = row["role"]
    old = {r["uid"]: r for r in db.execute("select * from notes where src=?", (src,))}
    pending = set(json.loads(row["missing"] or "[]"))
    missing = set()
    changes = []
    if prev and len(text) < 0.55 * len(prev[0]):
        raise ValueError("Текст резко сократился. Сохранён предыдущий снимок")
    with db:
        if role == "catalog":
            for url, name in json.loads(text).items():
                if not db.execute(
                    "select 1 from sources where project=? and url=?", (row["project"], url)
                ).fetchone():
                    source(db, row["project"], row["kind"], name, url, "web")
                    changes.append("+ " + name)
        elif role == "history":
            changes.append("Изменение редакции · сверьте с основным текстом")
            parent = row["url"].split("/post-")[0] + "/"
            for line in text.splitlines():
                match = NUM.match(line)
                if not match or "|" not in line:
                    continue
                point = match[2]
                for current in db.execute(
                    'select body from notes where project=? and link=? and point=? and sub=""',
                    (row["project"], parent, point),
                ):
                    active = next(
                        (
                            x
                            for x in current[0].splitlines()
                            if x.startswith(point + " ") or x.startswith(point + ". ")
                        ),
                        "",
                    )
                    if "|" in active and active.split("|")[-1].strip() != line.split("|")[-1].strip():
                        changes.append("⚠ Возможное расхождение санкций §" + point + " · сравните редакции")
            if "post-12532" in row["url"]:
                line = next(
                    (x for x in text.rsplit("Стало:", 1)[-1].splitlines() if x.startswith("1.20 ")), None
                )
                if line:
                    changes.append("§1.20 · " + line)
        else:
            known = {key for key, r in old.items() if r["code"] == "index"}
            blocks = parse_text(text, known)
            numbered = {k for k in blocks if "|" in k}
            if role == "index" and not numbered and any("|" in x for x in old):
                raise ValueError("Не найдена нумерация")
            if prev:
                before = {k for k in parse_text(prev[0], known) if "|" in k}
                if before and len(before & numbered) < len(before) * 0.65:
                    raise ValueError("Структура источника изменилась. Требуется сверка")
            else:
                before = set()
            for uid, (a, p, s, body) in blocks.items():
                if uid.startswith("text") and role == "index" and numbered:
                    continue
                if role == "index" and not numbered:
                    uid = "doc"
                if role == "index" and uid not in old and (s or "#" in uid) and (not prev or uid in before):
                    continue
                ref = refname(a, p, s) or row["name"][:55]
                if uid not in old and s and identity(a, p, s.replace("а", "a")) in old:
                    uid = identity(a, p, s.replace("а", "a"))
                if "#" in uid:
                    changes.append("⚠ Повтор номера " + ref + " · сравните формулировки")
                if uid in old:
                    r = old[uid]
                    if "⚠" in r["hint"]:
                        body = r["hint"].split("\n\n")[0] + "\n\n" + body
                    if r["body"] == body and not r["autoarch"]:
                        continue
                    db.execute(
                        "update notes set body=?,stamp=?,arch=case when autoarch then 0 else arch end,autoarch=0 where id=?",
                        (body, stamp, r["id"]),
                    )
                    changes.append("Обновлено " + r["ref"])
                else:
                    link = "" if role == "file" else row["url"]
                    db.execute(
                        """insert into notes(project,kind,tag,ref,title,body,article,point,sub,stamp,src,code,link,uid,origin)
                    values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            row["project"],
                            row["kind"],
                            row["name"],
                            ref,
                            body.splitlines()[0][:125],
                            body,
                            a,
                            p,
                            s,
                            stamp,
                            src,
                            "sync",
                            link,
                            uid,
                            "Снимок · " + stamp[:10],
                        ),
                    )
                    changes.append("+ " + ref)
            for k, r in old.items():
                if k in blocks or k == "doc" or r["arch"] or "|" not in k or not numbered:
                    continue
                if k in pending:
                    db.execute("update notes set arch=1,autoarch=1 where id=?", (r["id"],))
                    changes.append("Архив " + r["ref"])
                elif k in before and "#" not in k:
                    missing.add(k)
                    changes.append("Нет в снимке · ожидает повторной проверки " + r["ref"])
        summary = "\n".join(changes) or "Новый снимок"
        db.execute(
            "insert into history(src,stamp,summary,snapshot) values(?,?,?,?)", (src, stamp, summary, text)
        )
        db.execute(
            "update sources set checked=?,error='',missing=? where id=?",
            (stamp, dump(sorted(missing)) if missing else "", src),
        )
    return summary


def sync(db, project, ids=None, report=lambda s: None, cancel=lambda: False):
    done = set()
    while not cancel():
        rows = [
            r
            for r in db.execute(
                "select * from sources where project=? order by role='catalog' desc,id", (project,)
            )
            if r["id"] not in done and (ids is None or r["id"] in ids)
        ]
        if not rows:
            return
        for r in rows:
            if cancel():
                return
            src = r["id"]
            done.add(src)
            try:
                content = read_source(r)
                if cancel():
                    return
                before = db.execute("select max(id) from sources").fetchone()[0]
                msg = apply(db, src, content)
                if ids is not None and r["role"] == "catalog":
                    ids.update(x[0] for x in db.execute("select id from sources where id>?", (before,)))
            except Exception as exc:
                msg = "Ошибка · " + str(exc)[:240]
                with db:
                    db.execute("update sources set error=? where id=?", (msg, src))
            report(r["name"] + "  ·  " + msg[:260])
