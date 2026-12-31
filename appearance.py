"""Orbit palettes, accessible foregrounds, and locally drawn vector marks."""

import re
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QPushButton

PRESETS = {
    "Оригинал": ("#11131e", "#ada0ff", "#e9ecf8", "#b49bff"),
    "Лунный свет": ("#f2f5fc", "#4657bb", "#192642", "#4d42a7"),
    "Затемнение": ("#07090d", "#d3ddf6", "#f4f7ff", "#a6bcff"),
    "Аврора": ("#081c22", "#62debc", "#e0f9f5", "#6dede3"),
    "Туманность": ("#21132e", "#eea3eb", "#f6eaff", "#d5a9ff"),
    "Марс": ("#23171b", "#ffa584", "#fff2ec", "#ffc384"),
}
LOGOS = ["Орбита", "Спутник", "Двойная звезда", "Полюс"]
CUSTOM = "Моя тема"


def mix(a, b, t):
    return QColor.fromRgbF(
        *[x * (1 - t) + y * t for x, y in zip(QColor(a).getRgbF()[:3], QColor(b).getRgbF()[:3])]
    ).name()


def luminance(c):
    rgb = QColor(c).getRgbF()[:3]
    return sum(
        w * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4)
        for w, x in zip((0.2126, 0.7152, 0.0722), rgb)
    )


def contrast(a, b):
    x, y = sorted((luminance(a), luminance(b)))
    return (y + 0.05) / (x + 0.05)


def ink(c):
    return max(("#11121a", "#ffffff", "#000000"), key=lambda x: contrast(x, c))


def check(colors):
    bg, button, fg, accent = colors
    card = mix(bg, fg, 0.055)
    sel = mix(card, accent, 0.13)
    if min(contrast(fg, x) for x in (bg, card, sel)) < 4.5:
        return "Текст слишком близок к фону. Усильте контраст."
    if contrast(accent, card) < 3:
        return "Акцент сливается с карточкой. Выберите другой цвет."
    if contrast(button, bg) < 3:
        return "Кнопки сливаются с фоном. Измените их цвет."
    return ""


def config(w):
    name = w.get("palette", "Затемнение")
    if name == "Затмение":
        name = "Затемнение"
    if name not in [*PRESETS, CUSTOM]:
        name = "Оригинал"
    custom = w.get("customColors", "").split(",")
    if len(custom) != 4 or not all(re.fullmatch("#[0-9a-fA-F]{6}", x) for x in custom) or check(custom):
        custom = list(PRESETS["Оригинал"])
    logo = w.get("symbol", "Орбита")
    color = w.get("logoTone", "")
    return (
        name,
        custom,
        logo if logo in LOGOS else LOGOS[0],
        color if re.fullmatch("#[0-9a-fA-F]{6}", color) else "",
    )


def recolor(colors):
    bg, button, fg, accent = colors
    card = mix(bg, fg, 0.055)
    secondary = mix(bg, fg, 0.77)
    sel = mix(card, accent, 0.13)
    edge = mix(bg, fg, 0.20)
    light = luminance(bg) > 0.42
    rel = {}

    def setto(to, values):
        for k in values.split():
            rel["#" + k] = to

    setto(bg, "11131e 101320 18182a")
    setto(mix(bg, fg, 0.03), "161927 171a28 1c2030")
    setto(card, "191d2b 1a1e2d 1d2133 23273b 23283a")
    setto(mix(bg, fg, 0.09), "252a40 23283b 262a3d 292d41 2c3146 333951")
    setto(edge, "383d55 383e56 393c50 393e56 393f58 3a4059 3c415b 404562 41475e")
    setto(mix(bg, accent, 0.52), "493e73 555e7d 575879 5a4d91 646c92 665794")
    setto(sel, "302948 332d50 342e54 363056 413866 413967 403528 23374e 203c3e 1d393c 23344b")
    setto(mix(bg, accent, 0.11), "27253f 2b3048")
    setto(mix(bg, accent, 0.24), "514476 584b8a 6453af 635498")
    setto(fg, "e9ecf8 e5e8f6 e5e9f8 f3f1ff f4f5ff fbfaff d5dbed e1e5fa bdc6dd e1d8ff c7bee6 d7caff")
    setto(secondary, "a4adc5 a4aec7 a6afc9 a8b3cd 909bb7 797f98 b7c0da b9c1d9 c3cce4")
    setto(mix(accent, fg, 0.30), "cfbfff c0abff c5adff")
    setto(accent, "a292ff a392ff ab99ff ad9bff d1c7ff")
    setto(button, "a695ff c9bcff c6bbff d4cbff")
    setto(ink(button), "1b1732 272039")
    setto("#006657" if light else "#76e6c9", "71e2cc 75e0ce 81ead7")
    setto("#195590" if light else "#99cdff", "94caff 95cfff")
    setto("#885000" if light else "#ffd27d", "ffd27d ffcf7e ffd37f")
    return rel


def mark(original, logo, tone):
    if logo == "Орбита" and not tone:
        return original
    a = tone or "#a88aff"
    b = mix(a, "#ffffff", 0.58)
    d = mix(a, "#100d42", 0.52)
    ring = mix(a, "#71f9e3", 0.6)
    svg = (
        original.replace("#eee5ff", b)
        .replace("#b49bff", a)
        .replace("#7451e6", d)
        .replace("#92f6df", ring)
        .replace("#8ab4ff", b)
        .replace("#83f0ce", ring)
    )
    if logo == "Орбита":
        return svg
    defs = svg.split("</defs>")[0] + "</defs>"
    return (
        defs
        + {
            "Спутник": f"""<ellipse cx="12" cy="12" rx="10.9" ry="7.8" transform="rotate(-36 12 12)" fill="none" stroke="{a}" stroke-width="1.4"/>
        <circle cx="12" cy="12" r="6.1" fill="url(#planet)"/><circle cx="19.5" cy="5" r="2.9" fill="{ring}" stroke="{d}" stroke-width=".6"/>""",
            "Двойная звезда": f"""<g transform="rotate(-38 12 12)"><ellipse cx="12" cy="12" rx="11.6" ry="7.1" fill="none" stroke="{a}" stroke-width="1.1"/>
        <circle cx="7" cy="12" r="6.1" fill="url(#planet)"/><circle cx="18" cy="12" r="4.3" fill="url(#ring)"/>
        <circle cx="14" cy="4.9" r="1.6" fill="{b}"/></g>""",
            "Полюс": f"""<circle cx="12" cy="12" r="8" fill="url(#planet)"/><g transform="rotate(32 12 12)">
        <ellipse cx="12" cy="12" rx="4.2" ry="11.5" fill="none" stroke="{d}" stroke-width="2.6"/>
        <ellipse cx="12" cy="12" rx="4.2" ry="11.5" fill="none" stroke="{ring}" stroke-width="1.4"/>
        <circle cx="15.9" cy="8.4" r="2.1" fill="{b}"/></g>""",
        }[logo]
    )


def apply(w, name, custom, logo, tone):
    import theme
    from panels import EXTRA

    palette = PRESETS.get(name, custom)
    w.logo = logo
    w.logo_color = tone or palette[3]
    theme.TINT = {} if name == "Оригинал" else recolor(palette)
    theme.LOGO = mark(theme._ORBIT, logo, tone or ("" if name == "Оригинал" else palette[3]))
    theme.icon.cache_clear()
    qss = re.sub("#[0-9a-fA-F]{6}", lambda m: theme.tone(m[0]), theme.style + EXTRA)
    qss += """
    QSpinBox {border:1px solid #393f58;border-radius:7px;padding:4px;}
    QTabWidget::pane {border:none;}
    QTabBar::tab {padding:8px 14px;border-bottom:2px solid transparent;}
    QTabBar::tab:selected {border-bottom:2px solid #a292ff;}
    QDialog QCheckBox {padding:4px;}
    QCheckBox::indicator:unchecked {border:1px solid #575879; border-radius:4px; background:#101320;}
    QCheckBox::indicator:checked {border:1px solid #ad9bff; border-radius:4px;background:#514476;}
    QPushButton#voice:checked {color:white;}
    QPushButton#preset {padding:6px;}
    QLabel#notice {font-size:13px;}
    """
    if name != "Оригинал":
        bg, button, fg, accent = palette
        qss += f"""QPushButton#primary:hover {{background:{mix(button,ink(button),.065)};}}
         QPushButton#nav:checked {{border-color:{mix(bg,accent,.54)};}}
         QPushButton#voice:checked {{background:#a12648;}}
         QPlainTextEdit {{color:{fg};}}
         QLineEdit {{selection-color:{fg};}}
        """
    qss += f"QTextEdit#reader {{font-size:{w.reader_px}px;}}"
    QApplication.instance().setStyleSheet(re.sub("#[0-9a-fA-F]{6}", lambda m: theme.tone(m[0]), qss))
    if not w:
        return
    glyph = theme.system_icon()
    QApplication.instance().setWindowIcon(glyph)
    w.setWindowIcon(glyph)
    for dialog in QApplication.topLevelWidgets():
        if dialog != w and w.isAncestorOf(dialog):
            dialog.setWindowIcon(glyph)
    w.hud.setWindowIcon(glyph)
    w.tray.setIcon(w.windowIcon())
    w.brand.setPixmap(theme.icon("orbit", size=36).pixmap(36, 36))
    w.planet.setPixmap(theme.icon("orbit", size=70).pixmap(70, 70))
    w.loupe.setPixmap(theme.icon("search", size=21).pixmap(21, 21))
    for b in w.findChildren(QPushButton):
        key = b.property("glyph")
        if key:
            b.setIcon(theme.icon(key, "#272039" if b.objectName() == "primary" else "#c3cce4", 18))
    w.list.viewport().update()
    w.sync_spin()
    if w.current:
        v = w.body.verticalScrollBar().value()
        w.display(w.list.currentIndex())
        w.body.verticalScrollBar().setValue(v)
