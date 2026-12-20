# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Creates or updates a release on Codeberg (Forgejo API) and uploads its files.

    CODEBERG_TOKEN=... python3 codeberg_release.py OWNER/REPO TAG COMMIT NOTES_FILE FILE...
    CODEBERG_TOKEN=... GH_TOKEN=... python3 codeberg_release.py --archive OWNER/REPO KEEP_TAG

An existing release with the same tag is kept; files with the same name are replaced.

--archive makes room in the Codeberg storage quota: the files of every release except KEEP_TAG
are copied to the release with the same tag on GitHub (created if missing) and only then deleted
on Codeberg. Release texts and tags stay on Codeberg.
"""
import json
import os
import subprocess
import tempfile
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


def gh_release(tag: str, title: str, notes: str) -> None:
    if subprocess.run(["gh", "release", "view", tag], capture_output=True).returncode == 0:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(notes or title)
    subprocess.run(["gh", "release", "create", tag, "--title", title, "--notes-file", f.name, "--verify-tag"],
                   check=True)


def archive(repo: str, keep: str, token: str) -> int:
    base = f"/repos/{repo}/releases"
    page, releases = 1, []
    while True:
        status, batch = call("GET", f"{base}?limit=50&page={page}", token)
        if status != 200:
            print(f"Releases abfragen fehlgeschlagen ({status}): {batch}")
            return 1
        releases += batch
        if len(batch) < 50:
            break
        page += 1
    for rel in releases:
        if rel["tag_name"] == keep or not rel.get("assets"):
            continue
        tag = rel["tag_name"]
        print(f"{tag}: {len(rel['assets'])} Dateien nach GitHub verschieben")
        gh_release(tag, rel.get("name") or tag, rel.get("body") or "")
        with tempfile.TemporaryDirectory() as tmp:
            for a in rel["assets"]:
                path = Path(tmp) / a["name"]
                with urllib.request.urlopen(a["browser_download_url"], timeout=600) as r, open(path, "wb") as out:
                    while chunk := r.read(1 << 20):
                        out.write(chunk)
                if path.stat().st_size != a["size"]:
                    print(f"  {a['name']}: Größe passt nicht, bleibt auf Codeberg")
                    continue
                subprocess.run(["gh", "release", "upload", tag, str(path), "--clobber"], check=True)
                status, res = call("DELETE", f"{base}/{rel['id']}/assets/{a['id']}", token)
                if status != 204:
                    print(f"  {a['name']}: Löschen auf Codeberg fehlgeschlagen ({status}): {res}")
                    return 1
                print(f"  {a['name']} auf GitHub gesichert und auf Codeberg gelöscht")
                path.unlink()
    return 0


def main() -> int:
    if sys.argv[1] == "--archive":
        return archive(sys.argv[2], sys.argv[3], os.environ["CODEBERG_TOKEN"])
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
