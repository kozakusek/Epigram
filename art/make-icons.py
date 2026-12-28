#!/usr/bin/env python3
"""Renders the app icons from art/icon.svg. Run it again after changing the SVG.

Needs: pip install playwright, and Google Chrome (the same as the tests).
"""

import re
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SVG = (ROOT / "art/icon.svg").read_text(encoding="utf-8")

# Android crops the adaptive icon's foreground to a circle or rounded square: only the middle 66 of its
# 108 units are always shown. So the foreground is the shapes alone, smaller, on a clear background;
# the green comes from the background colour in android-web/res/values/app.xml.
FOREGROUND = re.sub(r"<rect [^>]*/>", "", SVG, count=1)
FOREGROUND = FOREGROUND.replace('viewBox="0 0 512 512"', 'viewBox="-147 -151 803 803"', 1)

ICONS = [
    (SVG, 512, "desktop/src/icon.png"),  # window and tray
    (SVG, 512, "desktop/build/icon.png"),  # Epigram.exe
    (SVG, 192, "android-web/res/mipmap-xxxhdpi/icon.png"),  # Android before 8
    (FOREGROUND, 432, "android-web/res/drawable-nodpi/icon_front.png"),  # Android 8 and newer
]

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome")
    for svg, size, target in ICONS:
        page = browser.new_page(viewport={"width": size, "height": size})
        sized = re.sub(r'width="512" height="512"', f'width="{size}" height="{size}"', svg, count=1)
        page.set_content(f"<style>html,body{{margin:0;background:transparent}}svg{{display:block}}</style>{sized}")
        page.screenshot(path=str(ROOT / target), omit_background=True)
        page.close()
        print("wrote", target)
    browser.close()
