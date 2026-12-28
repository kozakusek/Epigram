#!/usr/bin/env python3
"""Runs the userscript in Chrome against small copies of the Telegram Web K and A markup.

Needs: pip install playwright, and Google Chrome.
"""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "userscript/epigram.user.js").read_text(encoding="utf-8")
BRIDGE = (ROOT / "android-web/assets/bridge.js").read_text(encoding="utf-8")
STORE = """window.store = window.store || {};
window.GM_getValue = (k, d) => store[k] ?? d;
window.GM_setValue = (k, v) => { store[k] = v; };
window.GM_registerMenuCommand = () => {};"""
FAKE_BRIDGE = """window.toasts = []; window.files = {};
window.EpigramBridge = {
  getList: (t) => t === 'token' ? (sessionStorage.list || '') : '',
  setList: (t, text) => { sessionStorage.list = text; },
  toast: (t, text) => toasts.push(text),
  saveStart: (t, name) => { files[name] = { size: 0, ok: null }; window.current = name; return 1; },
  saveChunk: (t, id, data) => { files[current].size += atob(data).length; return true; },
  saveEnd: (t, id, ok) => { files[current].ok = ok; },
  appVersion: (t) => t === 'token' ? '1.0.0' : '',
  latestVersion: (t) => t === 'token' ? '1.1.0' : '',
};"""
# Version A's quote, as on the real page: the sender's name only, no ID.
QUOTE_A = ('<div class="message-subheader"><div class="EmbeddedMessage"><div class="message-text">'
           '<p class="embedded-text-wrapper" id="quote">quote</p><div class="message-title">'
           '<span class="embedded-sender-wrapper"><span class="embedded-sender">{name}</span></span></div></div></div></div>')
QUOTE = ('<div class="reply"><div class="reply-title"><span class="peer-title" data-peer-id="111">Spammer</span></div>'
         '<div class="reply-subtitle" id="quote">quote</div></div>')


def message_k(key, peer, name, text, reply=""):
    return (f'<div class="bubbles-group" id="g{key}"><div class="bubble is-in" data-mid="{key}" data-peer-id="-5">'
            f'<div class="name"><span class="peer-title" data-peer-id="{peer}">{name}</span></div>{reply}'
            f'<div class="message">{text}</div></div><div class="bubbles-group-avatar-container">'
            f'<div class="avatar bubbles-group-avatar" data-peer-id="{peer}">X</div></div></div>')


def message_a(key, peer, name, text, reply=""):
    return (f'<div class="sender-group-container" id="g{key}"><div><div class="Avatar" data-peer-id="{peer}">'
            f'<div class="inner"><img alt="{name}"></div></div></div><div class="Message message-list-item" '
            f'data-message-id="{key}"><span class="sender-title">{name}</span>{reply}<p class="message">{text}</p></div></div>')


def page_html(version):
    message = message_k if version == "K" else message_a
    own = "bubbles-group" if version == "K" else "sender-group-container"
    channel = -1234567890 if version == "K" else -1001234567890
    return ('<!doctype html><meta name="viewport" content="width=device-width"><div class="chat-info">'
            '<span class="peer-title" data-peer-id="-5">Neighbours</span></div><div class="MiddleHeader">'
            '<div class="ChatInfo"><h3 class="fullName">Neighbours</h3></div></div><div id="chat">'
            + message(1, 111, "Spammer", "spam")
            + message(2, 222, "Ann", "hi", QUOTE if version == "K" else QUOTE_A.format(name="Spammer"))
            + message(3, channel, "Channel", "post")
            + f'<div class="{own}" id="own"><div class="message">mine</div></div>'
            + message(4, 1112, "Other", "x") + "</div>")


def check(name, passed):
    if not passed:
        raise AssertionError(name)
    print("ok", name)


def run_version(browser, version, touch):
    context = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=touch, is_mobile=touch)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_content(page_html(version))
    page.evaluate("""() => { location.hash = '-5'; window.clicks = 0;
      for (const t of ['click', 'mousedown', 'touchstart']) chat.addEventListener(t, () => clicks++); }""")
    page.evaluate(STORE + SCRIPT)

    label = f"{version}/{'touch' if touch else 'mouse'}: "
    press = lambda locator: locator.tap() if touch else locator.click()
    button = lambda name: page.get_by_role("button", name=name, exact=True)
    visible = lambda selector: page.locator(selector).is_visible()
    store = lambda: json.loads(page.evaluate("Object.values(store)[0]"))

    def pick(selector, where):
        press(page.locator(".fab"))
        press(button("Pick a person from the chat"))
        press(page.locator(selector + " .message"))
        press(button(where))

    pick("#g1", "Everywhere")
    check(label + "hidden everywhere", not visible("#g1") and store()["global"] == [{"id": "111", "name": "Spammer"}])
    check(label + "others stay", all(visible(s) for s in ("#g2", "#g3", "#g4", "#own")))
    check(label + "Telegram got no click", page.evaluate("clicks") == 0)
    quote_box = "#g2 .reply" if version == "K" else "#g2 .EmbeddedMessage"
    check(label + "quote hidden", not visible("#quote"))
    check(label + "quote not clickable", page.evaluate(
        "q => getComputedStyle(document.querySelector(q)).pointerEvents", quote_box) == "none")
    page.evaluate("html => chat.insertAdjacentHTML('beforeend', html)",
                  (message_k if version == "K" else message_a)(9, 111, "Spammer", "new"))
    check(label + "new message hidden", not visible("#g9"))
    if version == "A":
        page.evaluate("""() => { document.querySelectorAll('[data-peer-id="111"] img').forEach(i => i.alt = 'Spam King');
          document.querySelector('.embedded-sender').textContent = 'Spam King';
          chat.append(document.createElement('i')); }""")
        check(label + "name follows a rename", store()["global"][0]["name"] == "Spam King")
        check(label + "quote hidden after a rename", not visible("#quote"))
    press(button("Undo"))
    check(label + "undo", visible("#g1") and visible("#g9") and visible("#quote"))

    pick("#g3", "In this group")
    check(label + "hidden in this group", not visible("#g3") and store()["groups"] == {
        "-5": {"name": "Neighbours", "people": [{"id": "-1234567890", "name": "Channel"}]}})
    open_group = """id => { location.hash = id; document.querySelectorAll('.bubble').forEach(b => b.dataset.peerId = id);
      chat.append(document.createElement('i')); }"""
    page.evaluate(open_group, "-6")
    page.wait_for_timeout(50)
    check(label + "visible in another group", visible("#g3"))
    page.evaluate(open_group, "-5")
    page.wait_for_timeout(50)
    check(label + "hidden again after going back", not visible("#g3"))

    press(page.locator(".fab"))
    press(button("Everywhere"))
    check(label + "moved to the global list", store()["groups"] == {} and store()["global"][0]["id"] == "-1234567890")
    press(button("Import"))
    page.locator("textarea").fill(json.dumps({"v": 2, "global": [], "groups": {"-5": {
        "name": "Neighbours", "people": [{"id": "111", "name": "Spammer"}, {"id": '"] {}', "name": "bad"}]}}}))
    press(button("Add to list"))
    check(label + "import drops bad IDs", not visible("#g1") and len(store()["groups"]["-5"]["people"]) == 1)
    check(label + "quote hidden where the person is hidden", not visible("#quote"))
    page.evaluate(open_group, "-6")
    page.wait_for_timeout(50)
    check(label + "quote shown in another group", visible("#quote"))
    page.evaluate(open_group, "-5")
    page.wait_for_timeout(50)
    press(page.get_by_text("Leave a “Hidden message” note"))
    check(label + "note instead of message", visible("#g1") and not visible("#g1 .message"))
    press(page.get_by_text("Hiding is on"))
    check(label + "switch off", visible("#g1 .message") and visible("#g3 .message"))
    clicks_before = page.evaluate("clicks")
    # The panel covers most of the narrow page; tap the free strip at its left edge.
    box = page.locator("#g2 .message").bounding_box()
    (page.touchscreen.tap if touch else page.mouse.click)(20, box["y"] + box["height"] / 2)
    check(label + "click outside closes the panel", page.locator(".panel").is_hidden() and visible(".fab"))
    check(label + "that click reached Telegram", page.evaluate("clicks") > clicks_before)

    # Hiding is off now, so hidden people can be picked again.
    lists = lambda: {"global": store()["global"], "groups": store()["groups"]}
    before = lists()
    pick("#g1", "Everywhere")
    check(label + "everywhere takes them out of their group", "-5" not in store()["groups"])
    press(button("Undo"))
    check(label + "undo brings the group entry back", lists() == before)
    pick("#g3", "In this group")
    check(label + "in this group takes them off the everywhere list",
          store()["global"] == [] and len(store()["groups"]["-5"]["people"]) == 2)
    check(label + "no script errors", not errors)
    context.close()


# Telegram's main menu (☰), built when it opens, as K and A do. K keeps it open after a click on an
# entry it does not know; A closes it after any click inside.
MENU_K = """<div id="column-left"><div class="item-main"><div class="sidebar-header">
  <button class="btn-menu-toggle" id="ham">menu</button></div></div></div>"""
MENU_A = """<div id="LeftMainHeader"><div class="DropdownMenu"><button id="ham">menu</button></div></div>"""
# With folders shown as a column, A puts ☰ there instead.
MENU_A_FOLDERS = """<div id="FoldersSidebar"><div class="DropdownMenu"><button id="ham">menu</button></div></div>"""
MAKE_MENU = {
    "K": """ham.addEventListener('click', () => {
      const open = document.querySelector('.btn-menu');
      if (open) { open.remove(); return; }
      document.body.insertAdjacentHTML('beforeend', '<div class="btn-menu active"><div class="btn-menu-item">'
        + '<span class="btn-menu-item-text">Settings</span></div><div class="btn-menu-footer">v1</div></div>');
    });""",
    "A": """ham.addEventListener('click', () => {
      document.body.insertAdjacentHTML('beforeend', '<div class="Menu"><div class="bubble menu-container">'
        + '<div class="MenuItem">Settings</div><div class="footer">v1</div></div></div>');
      const bubble = document.querySelector('.menu-container');
      bubble.addEventListener('click', () => document.querySelector('.Menu').remove());
      // A redraws the menu just after opening it, which throws out anything it did not make.
      setTimeout(() => { bubble.innerHTML = '<div class="MenuItem">Settings</div><div class="footer">v1</div>'; }, 300);
    });""",
}


def run_menu(browser, version, markup, where):
    context = browser.new_context(viewport={"width": 800, "height": 800})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_content(page_html(version) + markup)
    page.evaluate(MAKE_MENU[version])
    page.evaluate(STORE + SCRIPT)
    label = f"menu {version} ({where}): "
    page.locator(".fab").click()
    page.get_by_text("Eye button at the edge of the chat").click()
    page.get_by_role("button", name="Close", exact=True).click()
    check(label + "eye can be turned off", page.locator(".fab").is_hidden())
    page.locator("#ham").click()
    entry = page.locator(".epigram-entry")
    entry.wait_for()
    page.wait_for_timeout(500)
    check(label + "entry survives a redraw of the menu", entry.count() == 1)
    check(label + "entry is last but before the footer",
          entry.evaluate("e => e.nextElementSibling.className").endswith("footer"))
    entry.click()
    check(label + "entry opens the panel", page.locator(".panel").is_visible())
    page.wait_for_timeout(100)
    check(label + "Telegram's menu closes", page.locator(".btn-menu, .Menu").count() == 0)
    check(label + "eye stays off", page.locator(".fab").is_hidden())
    page.get_by_role("button", name="Close", exact=True).click()
    page.evaluate("ham.replaceWith(Object.assign(ham.cloneNode(true)))")  # a menu Epigram cannot find
    page.locator("#ham").click()
    page.locator(".fab").wait_for(timeout=6000)
    check(label + "eye comes back if the menu has no entry", page.locator(".toast").is_visible())
    check(label + "no script errors", not errors)
    context.close()


def run_android_bridge(browser):
    context = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
    context.route("**/*", lambda route: route.fulfill(body=page_html("K"), content_type="text/html"))
    page = context.new_page()
    code = FAKE_BRIDGE + BRIDGE.replace("%TOKEN%", "token").replace("/*%SCRIPT%*/", SCRIPT)

    def load():
        page.goto("https://web.telegram.org/k/")
        page.evaluate(code)
        page.evaluate(code)

    load()
    check("bridge: one copy after a second injection", page.locator(".fab").count() == 1)
    page.locator(".toast").get_by_text("Epigram 1.1.0 is out").wait_for()
    check("bridge: a new version shows a dot on the eye", "news" in page.locator(".fab").get_attribute("class"))
    page.get_by_role("button", name="Later", exact=True).tap()
    page.locator(".fab").tap()
    page.get_by_role("button", name="Pick a person from the chat").tap()
    page.locator("#g1 .message").tap()
    page.get_by_role("button", name="In this group").tap()
    load()
    check("bridge: list survives a restart", not page.locator("#g1").is_visible())
    page.wait_for_timeout(300)
    check("bridge: the new-version banner shows only once", page.locator(".toast").is_hidden())
    page.evaluate("""() => {
      const link = (size, name) => Object.assign(document.createElement('a'),
        { href: URL.createObjectURL(new Blob([new Uint8Array(size)])), download: name });
      const a = link(1500000, 'a.bin'); document.body.append(a);
      a.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
      setTimeout(() => { a.remove(); URL.revokeObjectURL(a.href); link(2, 'b.txt').click(); }, 600);
    }""")
    page.wait_for_timeout(1200)
    check("bridge: files are saved", page.evaluate("files") == {
        "a.bin": {"size": 1500000, "ok": True}, "b.txt": {"size": 2, "ok": True}})
    page.locator(".fab").tap()
    page.get_by_role("button", name="Export", exact=True).tap()
    page.get_by_role("button", name="Save as file", exact=True).tap()
    page.wait_for_function("window.files['epigram-list.json'] && files['epigram-list.json'].ok !== null")
    check("bridge: list saved as a file", page.evaluate("files['epigram-list.json'].ok") is True)
    context.close()


# Stands in for the camera: films the image in window.codeUrl in a full HD frame.
FAKE_CAMERA = """navigator.mediaDevices.getUserMedia = async () => {
  const img = new Image(); img.src = window.codeUrl; await img.decode();
  const c = document.createElement('canvas'); c.width = 1920; c.height = 1080;
  const x = c.getContext('2d');
  const side = 800; // the code fills three quarters of the frame's height, at a slight angle
  const draw = () => { x.fillStyle = '#777'; x.fillRect(0, 0, 1920, 1080);
    x.save(); x.translate(960, 540); x.rotate(0.05); x.drawImage(img, -side / 2, -side / 2, side, side); x.restore(); };
  draw(); setInterval(draw, 100);
  return c.captureStream(10);
};"""


def people(count, start=0):
    names = ["Zoë 🙂", "Ann", "Олег", "Bartholomew the Long-Named"]
    return [{"id": str(1000 + start + i * 7919), "name": f"{names[i % 4]} {i}"} for i in range(count)]


def transfer_lists(count):
    return {"v": 2, "global": people(count // 2),
            "groups": {"-5": {"name": "Neighbours", "people": people(count - count // 2, 500000)}}}


def run_transfer(browser):
    context = browser.new_context(viewport={"width": 800, "height": 900})
    context.route("**/*", lambda route: route.fulfill(body=page_html("K"), content_type="text/html"))

    def open_page(extra=""):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("https://web.telegram.org/k/")
        page.evaluate("window.store = {};" + extra + STORE + SCRIPT)
        return page, errors

    def lists(page):
        text = page.evaluate("Object.values(store)[0] || '{}'")
        data = json.loads(text)
        return {"v": 2, "global": data.get("global"), "groups": data.get("groups")}

    def paste(page, data):
        page.locator(".fab").click()
        page.get_by_role("button", name="Import", exact=True).click()
        page.locator("textarea").fill(json.dumps(data))
        page.get_by_role("button", name="Add to list", exact=True).click()

    for count in (1, 40, 150, 260):
        data = transfer_lists(count)
        sender, sender_errors = open_page()
        paste(sender, data)
        sender.get_by_role("button", name="Export", exact=True).click()
        sender.get_by_role("button", name="Show QR code", exact=True).click()
        url = sender.locator("canvas").evaluate("c => c.toDataURL()")
        width = sender.locator("canvas").evaluate("c => c.width")
        sender.locator(".overlay").click()
        check(f"QR code with {count} people: a click closes it", sender.locator(".overlay").is_hidden())
        receiver, receiver_errors = open_page(f"window.codeUrl = {json.dumps(url)};" + FAKE_CAMERA)
        receiver.locator(".fab").click()
        receiver.get_by_role("button", name="Import", exact=True).click()
        receiver.get_by_role("button", name="Scan a QR code", exact=True).click()
        receiver.wait_for_function("Object.values(store).length > 0", timeout=15000)
        check(f"QR code with {count} people ({width} px) scans back",
              lists(receiver) == data and not sender_errors and not receiver_errors)
        sender.close()
        receiver.close()

    page, errors = open_page()
    paste(page, transfer_lists(1200))
    page.get_by_role("button", name="Export", exact=True).click()
    page.get_by_role("button", name="Show QR code", exact=True).click()
    page.get_by_text("too long for a QR code").wait_for()
    check("too long for a QR code: says so", page.locator("canvas").count() == 0)

    data = transfer_lists(30)
    page, errors = open_page()
    paste(page, data)
    page.get_by_role("button", name="Export", exact=True).click()
    with page.expect_download() as download:
        page.get_by_role("button", name="Save as file", exact=True).click()
    path = download.value.path()
    check("file is saved as epigram-list.json", download.value.suggested_filename == "epigram-list.json")
    check("saved file holds the list", {**json.loads(Path(path).read_text(encoding="utf-8")), "v": 2} == data)
    other, other_errors = open_page()
    other.locator(".fab").click()
    other.get_by_role("button", name="Import", exact=True).click()
    with other.expect_file_chooser() as chooser:
        other.get_by_role("button", name="Open a file", exact=True).click()
    chooser.value.set_files(path)
    other.wait_for_function("Object.values(store).length > 0")
    check("opened file adds the list", lists(other) == data and not errors and not other_errors)
    context.close()


with sync_playwright() as playwright:
    chrome = playwright.chromium.launch(channel="chrome", args=["--no-sandbox"])
    for web_version in "KA":
        for with_touch in (False, True):
            run_version(chrome, web_version, with_touch)
    run_menu(chrome, "K", MENU_K, "header")
    run_menu(chrome, "A", MENU_A, "header")
    run_menu(chrome, "A", MENU_A_FOLDERS, "folder column")
    run_android_bridge(chrome)
    run_transfer(chrome)
    chrome.close()
