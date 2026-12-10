"""Shared helper for the browser tests: a Chromium for Playwright (its own build, else any Chrome/Chromium on this
machine), or None with the reason. Never installs anything."""
import glob
import os


def launch(p):
    exes = [None] + sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium*/chrome-*/chrome*")),
                           reverse=True) + ["/usr/bin/google-chrome", "/usr/bin/chromium"]
    err = ""
    for exe in exes:
        if exe and not (os.path.isfile(exe) and os.access(exe, os.X_OK)):
            continue
        try:
            return (p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()), ""
        except Exception as e:
            err = str(e).splitlines()[0][:120]
    return None, err or "no Chromium found"


def page_route(html, stub, delay=None):
    """A Playwright route handler: / -> html, /api/<x> -> stub.get(path, {}) as JSON; paths in `delay` never answer
    (the view stays in its loading state)."""
    import json

    def route(r):
        u = r.request.url
        path = "/" + u.split("://", 1)[-1].split("/", 1)[-1].split("?")[0].split("#")[0]
        if path == "/":
            return r.fulfill(status=200, content_type="text/html", body=html)
        if delay and path in delay:
            return None  # left pending
        if path.startswith("/api/"):
            return r.fulfill(status=200, content_type="application/json", body=json.dumps(stub.get(path, {})))
        return r.fulfill(status=404, body="")
    return route
