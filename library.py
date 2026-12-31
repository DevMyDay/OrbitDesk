import sqlite3, json, re, difflib
from pathlib import Path
from collections import defaultdict
from functools import lru_cache

from catalog import BASE, open_db, KINDS, REGION

# The raw article text stays intact. Only the search index is normalised.
token = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+")


def norm(s):
    return " ".join(w.replace(",", ".") for w in token.findall(s.lower().replace("ё", "е")))


stop = set(
    "покажи найди найти открой мне пожалуйста статья статьи статью ст пункт по и на в про для о с из за".split()
)
digits = "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split()
numbers = {v: i for i, v in enumerate(digits)}
numbers.update(
    {
        v: i * 10
        for i, v in enumerate(
            "двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто".split(), 2
        )
    }
)


def spoken(q):
    s = norm(q)
    if not re.search(r"\b(ук|пк|ак|дк|стать[яюи]|пункт|точка)\b", s):
        return s
    parts = s.split()
    out = []
    while parts:
        w = parts.pop(0)
        if w in numbers:
            n = numbers[w]
            if n >= 20 and parts and 0 < numbers.get(parts[0], 100) < 10:
                n += numbers[parts.pop(0)]
            w = str(n)
        if w == "точка":
            w = "."
        out.append(w)
    return " ".join(out).replace(" . ", ".")


def parse(q):
    q = spoken(q)
    for a, b in [
        ("ко ап", "коап"),
        ("к о а п", "коап"),
        ("у к", "ук"),
        ("п к", "пк"),
        ("а к", "ак"),
        ("д к", "дк"),
        ("точка", "."),
    ]:
        q = re.sub(r"\b" + a + r"\b", b, q)
    q = q.replace(" . ", ".")
    return [k for k in q.split() if k not in stop] or q.split()


class Index:
    def __init__(self, db, project):
        self.project = project
        self.rows = {
            r["id"]: r
            for r in db.execute(
                "select n.*,coalesce(e.summary,'') summary,coalesce(e.synonyms,'') synonyms from notes n left join extras e on e.note=n.id where project=? order by n.id",
                (project,),
            )
        }
        self.docs = {}
        self.vocab = defaultdict(set)
        for i, r in self.rows.items():
            head = norm(r["ref"] + " " + r["title"])
            tag = norm(r["tag"])
            body = norm(r["body"] + " " + r["summary"] + " " + r["synonyms"])
            self.docs[i] = (head, tag, body)
            for w in (head + " " + tag + " " + body).split():
                if len(w) > 3:
                    self.vocab[len(w)].add(w)
        self.highlight = []

    def fuzzy(self, k):
        if len(k) < 4 or len(k) > 36 or k[0].isdigit():
            return []
        pool = (
            w
            for length in range(len(k) - 1, len(k) + 2)
            for w in self.vocab[length]
            if w[:2] == k[:2] or w[-3:] == k[-3:]
        )
        return difflib.get_close_matches(k, pool, n=4, cutoff=0.78)

    def search(self, q, mode="all", tag=""):
        part = re.search(r"(?i)(?<!\w)(?:ч(?:асть)?|пункт|п)\.?\s*(\d+(?:[.,]\d+)*)\b", q)
        art = re.search(r"(?i)(?<!\w)(?:ст(?:атья|атью|атьи)?)\.?\s*(\d+(?:[.,]\d+)*)\b", q)
        keys = parse(q)
        if part:
            keys = [k for k in keys if k not in ("п", "ч", "часть")]
        pool = [
            i
            for i, r in self.rows.items()
            if bool(r["arch"]) == (mode == "archive")
            and (mode in ("all", "archive") or mode == "star" and r["star"] or mode == r["kind"])
            and (not tag or r["tag"] == tag)
        ]

        def fits(r):
            if r["src"] and not r["uid"] == "doc":
                if (
                    not part
                    and not art
                    and r["article"]
                    and any(k in ("ук", "коап", "тк", "гк", "пк") for k in keys)
                ):
                    if any(k.isdecimal() and k != r["article"] for k in keys):
                        return False
                if art and r["article"] != art[1].replace(",", "."):
                    return False
                if part and r["point"] != part[1].replace(",", "."):
                    return False
            return True

        pool = [i for i in pool if fits(self.rows[i])]
        self.highlight = keys.copy()
        if part:
            self.highlight.insert(0, part[0])
        if not keys:
            return sorted(
                pool,
                key=lambda i: (
                    list(KINDS).index(self.rows[i]["kind"]),
                    self.rows[i]["uid"] != "doc",
                    i if self.rows[i]["src"] else -i,
                ),
            )
        points = dict.fromkeys(pool, 0)
        for k in keys:
            number = k[0].isdigit()

            def hits(variants):
                out = {}
                for i in pool:
                    head, group, body = self.docs[i]
                    best = 0
                    r = self.rows[i]
                    if number and r["src"] and (r["article"] or r["point"] or r["uid"] == "doc"):
                        if k == r["point"]:
                            out[i] = 150 - 20 * bool(r["sub"]) + 10 * ("⚠" in r["hint"])
                        elif k == r["article"]:
                            out[i] = 120 if r["point"] or r["sub"] else 200
                        elif r["article"] + "." + r["point"] == k:
                            out[i] = 100
                        continue
                    if k in ("ук", "коап", "тк", "гк", "пк", "пдд") and r["src"] and k not in group.split():
                        continue
                    for v in variants:
                        if number or len(v) <= 2:
                            h = " " + v + " "
                            if h in " " + norm(self.rows[i]["ref"]) + " ":
                                best = 120
                            elif h in " " + head + " ":
                                best = 50
                            elif h in " " + group + " ":
                                best = 15
                            elif h in " " + body + " ":
                                best = 3
                        elif v in head:
                            best = 84 if v == norm(self.rows[i]["title"]) else 40 if v in head.split() else 28
                        elif v in group:
                            best = 16
                        elif v in body:
                            best = 5
                        if best:
                            break
                    if best:
                        out[i] = best
                return out

            out = hits([k])
            if not out and k not in ("ук", "коап", "тк", "гк", "пк", "пдд"):
                variants = self.fuzzy(k)
                if len(k) >= 6 and not number:
                    variants = variants + [k[:-2]]
                self.highlight.extend(variants)
                out = hits(variants)
            if not out:
                return []
            pool = list(out)
            for i in pool:
                points[i] += out[i]
        phrase = " ".join(keys)

        def rank(i):
            h, g, b = self.docs[i]
            r = self.rows[i]
            partial = 0
            if part and re.search(r"(?i)\b(?:ч(?:асть)?|пункт|п)\.?\s*" + part[1] + r"\b", r["body"]):
                partial = 14
            return (
                points[i]
                + partial
                + (60 if phrase in h else 12 if phrase in b else 0)
                + 100 * (norm(r["ref"]) == phrase)
                + int(r["star"]),
                r["kind"] == "law",
                -len(b),
            )

        result = sorted(pool, key=rank, reverse=True)
        if mode == "all":
            order = list(dict.fromkeys(self.rows[i]["kind"] for i in result))
            result.sort(key=lambda i: order.index(self.rows[i]["kind"]))
        return result


def read_file(path):
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("Файл больше 8 МБ")
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1251")
    if "\0" in text or not text.strip():
        raise ValueError("Нужен непустой текстовый файл")
    return text.replace("\r\n", "\n")


def sections(text, name, split):
    if not split:
        return [(name, name, text, "")]
    group = name
    ref = ""
    title = name
    start = 0
    result = []
    pattern = r"(?im)^(?:\[([^|\]\n]+)\s*\|\s*([^\]\n]+)\]|((?:статья|ст\.|пункт|правило)\s*\d+(?:\.\d+)*|\d+(?:\.\d+)+)(?=[.\s):]|$)[^\n]*|#{1,4} [^\n]+)"
    for m in re.finditer(pattern, text):
        if text[start : m.start()].strip():
            result.append((group, title, text[start : m.start()], ref))
        if m[1]:
            group = m[2].strip()
        title = m[0].lstrip("# ").strip()[:140]
        ref = (m[3] or "").strip()
        start = m.start()
    if text[start:].strip():
        result.append((group, title, text[start:], ref))
    return result
