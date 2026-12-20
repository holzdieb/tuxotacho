# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Creates or updates a release on Codeberg (Forgejo API) and uploads its files.

    CODEBERG_TOKEN=... python3 codeberg_release.py OWNER/REPO TAG COMMIT NOTES_FILE FILE...

An existing release with the same tag is kept; files with the same name are replaced.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

API = "https://codeberg.org/api/v1"


def call(method: str, path: str, token: str, data: bytes | None = None, ctype: str = "application/json"):
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", "token " + token)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            body = r.read()
            return r.status, json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def multipart(name: str, content: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"attachment\"; filename=\"{name}\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n").encode()
    return head + content + f"\r\n--{boundary}--\r\n".encode(), "multipart/form-data; boundary=" + boundary


def main() -> int:
    repo, tag, commit, notes_file, *files = sys.argv[1:]
    token = os.environ["CODEBERG_TOKEN"]
    base = f"/repos/{repo}/releases"
    notes = Path(notes_file).read_text(encoding="utf-8").strip()

    status, rel = call("GET", f"{base}/tags/{urllib.parse.quote(tag)}", token)
    if status == 404:
        payload = {"tag_name": tag, "target_commitish": commit, "name": "TuxoTacho " + tag.lstrip("v"),
                   "body": notes, "draft": False, "prerelease": False}
        status, rel = call("POST", base, token, json.dumps(payload).encode())
        if status != 201:
            print(f"Release anlegen fehlgeschlagen ({status}): {rel}")
            return 1
        print(f"Release {tag} angelegt: {rel['html_url']}")
    elif status != 200:
        print(f"Release abfragen fehlgeschlagen ({status}): {rel}")
        return 1
    else:
        print(f"Release {tag} gibt es schon, Dateien werden ergänzt: {rel['html_url']}")

    existing = {a["name"]: a["id"] for a in rel.get("assets") or []}
    for f in files:
        p = Path(f)
        if p.name in existing:
            call("DELETE", f"{base}/{rel['id']}/assets/{existing[p.name]}", token)
        data, ctype = multipart(p.name, p.read_bytes())
        status, res = call("POST", f"{base}/{rel['id']}/assets?name={urllib.parse.quote(p.name)}", token, data, ctype)
        if status != 201:
            print(f"Hochladen von {p.name} fehlgeschlagen ({status}): {res}")
            return 1
        print(f"  {p.name} hochgeladen ({p.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
