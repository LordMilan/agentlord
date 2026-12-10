#!/usr/bin/env python3
"""Render the PWA icons from dashboard/static/icons/icon.svg (the hex "M" logo) with headless Chromium (Playwright).

  python3 scripts/make-pwa-icons.py      -> icon-192.png, icon-512.png, icon-maskable-512.png, apple-touch-icon.png
Maskable: the logo sits inside the 80 % safe zone on a full-bleed background, so Android's circle/squircle crop
never cuts it. Re-run after changing the SVG, then commit the PNGs (the phone has no Playwright).
"""
import os
from playwright.sync_api import sync_playwright

D = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "dashboard", "static", "icons")
SVG = open(os.path.join(D, "icon.svg")).read()
BG = "#05090e"
JOBS = [("icon-192.png", 192, 1.0), ("icon-512.png", 512, 1.0), ("icon-maskable-512.png", 512, 0.72),
        ("apple-touch-icon.png", 180, 0.86)]

with sync_playwright() as p:
    exe = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None
    b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
    for name, size, scale in JOBS:
        pg = b.new_page(viewport={"width": size, "height": size}, device_scale_factor=1)
        inner = int(size * scale)
        pg.set_content(f"""<html><body style="margin:0;background:{BG};width:{size}px;height:{size}px;display:grid;place-items:center">
<div style="width:{inner}px;height:{inner}px">{SVG.replace('<svg ', f'<svg width="{inner}" height="{inner}" ')}</div></body></html>""")
        pg.screenshot(path=os.path.join(D, name), omit_background=False)
        pg.close()
        print("wrote", name, size)
    b.close()
