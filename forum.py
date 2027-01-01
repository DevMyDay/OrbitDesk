"""Discover documents under an explicitly chosen public forum section."""

import re
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit, unquote, parse_qsl, urlencode
from bs4 import BeautifulSoup

EXCLUDE = re.compile(
    r"жалоб|обжаловани[ея] наказан|заявк|заявлени[ея] на|анкеты|личные дела|жаловаться|zhalob|complaint|reports?[-./]|zayavk|appeals?"
    r"|zayavleniy|obrashcheniya-(?:v-|grazhdan\.)|otchety-|личн(?:ая|ые) (?:информац|данн)|обращения (?:в |граждан$)"
    r"|(?:рассмотренные|отклон[её]нные|одобренные) обращения|отдел кадров|rp[- ]ситуаци|отч[её]ты|биографи|резюме|черн(?:ый|ые) спис|архив|(?:^|/)archive|(?:^|/)arkhiv|(?:^|/)arhiv|@[\w.]",
    re.I,
)
DOCUMENT = re.compile(
    r"правил|закон|кодекс|коап|устав|регламент|положени[ея]|порядок|ппо\b|конституц|пдд\b|инструкци|директива|руководство|норматив|приказ|постановлени|федеральн|\b(?:ук|тк|гк|пк|ак|гпк|упк)\b|rules|law|charter|constitution|code\b",
    re.I,
)
SECTIONS = re.compile(r"/(?:forums?|categories|category|sections?|boards?|f)(?:/|\.|$)|/viewforum\.php", re.I)
TOPICS = re.compile(r"/(?:threads?|topics?|discussions?|t)(?:/|\.|$)|/viewtopic\.php", re.I)
CODES = [
    ("КоАП", r"кодекс.*административн\w* правонарушен"),
    ("УК", r"уголовн\w+ кодекс"),
    ("ГК", r"гражданск\w+ кодекс"),
    ("ПК", r"процессуальн\w+ кодекс"),
    ("ТК", r"трудов\w+ кодекс"),
    ("ПДД", r"правила дорожного движения"),
]
MAX_PAGES = 100
MAX_TOPICS = 500


def category(text, fallback):
    if re.search(r"устав|внутренний регламент|правила подачи объявлений|charter", text, re.I):
        return "org"
    if re.search(
        r"законодат|кодекс|конституци|федеральный закон|правила дорожного движения|\b(?:ук|коап|пдд|гк|тк|пк)\b",
        text,
        re.I,
    ):
        return "law"
    if re.search(r"правил|rules", text, re.I):
        return "rules"
    return fallback


def document_title(title):
    for code, expr in CODES:
        if re.search(expr, title, re.I) and not re.search(r"\b" + code + r"\b", title, re.I):
            return code + " · " + title
    return title


def normalized(url, base=None):
    if base:
        url = urljoin(base, url)
    u = urlsplit(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None or "\\" in url:
        return ""
    if base and (u.netloc.lower() != urlsplit(base).netloc.lower() or u.scheme != urlsplit(base).scheme):
        return ""
    query = [
        (k, v)
        for k, v in parse_qsl(u.query)
        if not k.startswith("utm_") and k.lower() not in ("sid", "ref", "fbclid", "gclid")
    ]
    if any(
        k.lower() in ("token", "key", "auth", "access_token", "session", "signature", "api_key")
        for k, v in query
    ):
        return ""
    path = (
        re.sub(r"/(?:unread|latest|post-\d+|page-\d+)/?$", "/", u.path) if TOPICS.search(u.path) else u.path
    )
    if re.search(r"/(?:threads|forums|categories)/[^/]+\.\d+$", path):
        path += "/"
    return urlunsplit((u.scheme, u.netloc.lower(), path, urlencode(sorted(query)), ""))


def key(url):
    u = urlsplit(url)
    xf = re.search(r"/threads/(?:[^/]*\.)?(\d+)/?$", u.path)
    if xf:
        return u.netloc.lower() + "/threads/" + xf[1]
    if re.search(r"/post-\d+", u.path):
        return url
    return normalized(url)


def page_root(url):
    u = urlsplit(url)
    return (
        re.sub(r"/page-\d+/?$", "", u.path).rstrip("/"),
        tuple((k, v) for k, v in parse_qsl(u.query) if k not in ("page", "start", "offset")),
    )


def scan(html, url, kind):
    soup = BeautifulSoup(
        html, "html.parser", **({"from_encoding": "utf-8"} if isinstance(html, bytes) else {})
    )
    if soup.select_one('#challenge-form, form[action*="captcha"]'):
        raise ValueError("Форум требует проверку доступа")
    title = soup.select_one("h1")
    if title:
        kind = category(title.get_text(" ", strip=True), kind)
    links = []
    skip = 0
    anchors = soup.select(
        ".structItem-title a[href],.node-title a[href],a.subNodeLink[href],a.topictitle[href],a.forumtitle[href],.topic-title a[href],.forum-title a[href],a.title.raw-topic-link[href]"
    )
    structured = bool(anchors)
    if not anchors:
        anchors = soup.select(
            'main a[href], article a[href], body > a[href],a[href*="/threads/"],a[href*="/forums/"]'
        )
    for a in anchors:
        target = normalized(a["href"], url)
        text = " ".join(a.get_text(" ", strip=True).split())[:180]
        if not target or not text or target == url:
            continue
        parsed = urlsplit(target)
        if re.search(r"(?:prefix_id|filter|order|direction|sort|action)=", parsed.query):
            continue
        if re.search(r"[a-z]+_[a-z]+", text, re.I) or EXCLUDE.search(text + " " + unquote(parsed.path)):
            skip += 1
            continue
        if a.find_parent(["nav", "aside", "footer", "header"]) or a.find_parent(class_="pageNav"):
            continue
        cls = a.get("class", [])
        sub = bool(
            SECTIONS.search(parsed.path)
            or "forumtitle" in cls
            or a.find_parent(class_=["node-title", "forum-title"])
        )
        topic = bool(
            TOPICS.search(parsed.path)
            or "topictitle" in cls
            or a.find_parent(class_=["structItem-title", "topic-title"])
            or "raw-topic-link" in cls
        )
        if sub and not topic:
            if page_root(target) == page_root(url):
                continue
            if parsed.hostname == "forum.regionrp.com" and not re.search(
                r"правил|законодательн|организаци|^правительство$|^мвд$|^гибдд$|городская больница|^сми|вооруж[её]нные силы|устав|регламент",
                text,
                re.I,
            ):
                skip += 1
                continue
            links.append(("child", target, category(text, kind), text))
        elif topic or (not structured and not SECTIONS.search(url)):
            if parsed.hostname == "forum.regionrp.com" and re.search(
                r"исковое|судебное дело|в отношении|заявлени[ея]|запрос на|расследование|нарушени[ея] (?:ук|коап|устава|правил)",
                text,
                re.I,
            ):
                skip += 1
                continue
            if not DOCUMENT.search(text) and (
                "forum.regionrp.com" == parsed.hostname or not structured and not topic
            ):
                skip += 1
                continue
            links.append(("topic", target, category(text, kind), document_title(text)))
    for a in soup.select(
        "a[rel~=next],.pageNav a[href], .pagination a[href], a.pageNav-jump--next[href], a.pageNavSimple-el--next[href]"
    ):
        nxt = normalized(a.get("href", ""), url)
        if (
            nxt
            and nxt != url
            and page_root(nxt) == page_root(url)
            and re.search(r"page-\d+|[?&](?:page|start|offset)=\d+", nxt)
        ):
            links.append(("next", nxt, kind, ""))
    return links, skip


@dataclass
class Report:
    pages: int = 0
    documents: int = 0
    related: int = 0
    duplicates: int = 0
    skipped: int = 0
    added: int = 0
    changed: int = 0
    archived: int = 0
    unchanged: int = 0
    errors: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    canceled: bool = False

    def summary(self):
        title = "Остановлено" if self.canceled else "Завершено с замечаниями" if self.errors else "Готово"
        return (
            f"{title}   ·   Страниц {self.pages}   ·   Документов {self.documents}   ·   Связанных источников {self.related}\n"
            f"Позиций добавлено {self.added}   ·   Обновлено {self.changed}   ·   В архив {self.archived}\n"
            f"Повторы ссылок {self.duplicates}   ·   Пропущено {self.skipped}   ·   Ошибок {len(self.errors)}"
        )

    def details(self):
        return "\n".join([*self.errors, *self.lines])


def discover(url, kind, fetch, report, cancel, emit):
    root = normalized(url)
    if not root or EXCLUDE.search(unquote(urlsplit(root).path)):
        raise ValueError("Нужен адрес публичного раздела без данных авторизации")
    pages = deque([(root, kind)])
    scheduled = {root}
    topics = {}
    failed = []
    while pages and not cancel():
        current, scope = pages.popleft()
        emit("Раздел  ·  " + current)
        try:
            data, mime = fetch(current)
            if "html" not in mime:
                raise ValueError("Нужна страница HTML")
            links, n = scan(data, current, scope)
        except Exception as exc:
            if current == root:
                raise
            failed.append(f"{current}  ·  {exc}")
            continue
        report.pages += 1
        report.skipped += n
        for role, link, subkind, title in links:
            if role != "topic":
                if link in scheduled:
                    continue
                if len(scheduled) >= MAX_PAGES:
                    raise ValueError(f"Более {MAX_PAGES} страниц. Укажите более узкий раздел.")
                scheduled.add(link)
                pages.append((link, subkind))
            else:
                identifier = key(link)
                if identifier in topics:
                    report.duplicates += 1
                    continue
                topics[identifier] = (link, {"name": title, "kind": subkind})
                if len(topics) > MAX_TOPICS:
                    raise ValueError(f"Более {MAX_TOPICS} тем. Укажите более узкий раздел.")
    if cancel():
        return {}
    if failed:
        report.errors.extend(failed)
        if not topics:
            raise ValueError("Раздел прочитан частично. Предыдущий каталог сохранён. Повторите проверку.")
    if not topics:
        raise ValueError("Открытых тем не найдено. Проверьте раздел или добавьте прямую ссылку.")
    return dict(topics.values())
