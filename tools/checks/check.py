#!/usr/bin/env python3
"""Checks the site's files without a browser. Run from anywhere:  python3 tools/checks/check.py

Fails when, on a published page (everything except archive/):
- a link, image, script or stylesheet points at a file or #section on this site that doesn't exist
- a photo has no width and height, or any image's don't have the shape of the picture itself (the page jumps as it
  loads). SVGs may leave them out: the CSS sizes the logos.
- the page loads the analytics but not links.js, so its clicks aren't counted
- a homepage project row has no data-project name for the analytics
and when any JPEG, PNG or video in the repo says which camera took it, when or where. The harmless EXIF that
image tools write (pixel size, orientation, colour space) is fine.

External links are left alone: some sites refuse automated requests although the link is fine.
Standard library only.
"""
import re
import struct
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SITE = "marcuslab.uk"
TOLERANCE = 0.02        # width/height may be rounded, but not the wrong shape
problems = []


def problem(where, what):
    problems.append(f"{where}: {what}")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.refs, self.ids, self.imgs, self.scripts, self.rows = [], set(), [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a, line = dict(attrs), self.getpos()[0]
        if a.get("id"):
            self.ids.add(a["id"])
        for name in ("href", "src", "poster"):
            if a.get(name):
                self.refs.append((line, a[name]))
        for part in (a.get("srcset") or "").split(","):
            if part.strip():
                self.refs.append((line, part.split()[0]))
        if tag == "img":
            self.imgs.append((line, a))
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        if tag == "li" and "row" in (a.get("class") or "").split():
            self.rows.append((line, a))


def local(ref, base):
    """The site path a reference points at, and its #section, or None for anything off-site."""
    u = urlsplit(urljoin(f"https://{SITE}{base}", ref))
    if u.scheme not in ("http", "https") or u.hostname != SITE:
        return None
    return unquote(u.path), unquote(u.fragment)


def file_for(path):
    f = ROOT / path.lstrip("/")
    if f.is_dir():
        f = f / "index.html"
    return f if f.is_file() else None


def size(f):
    """Width and height of a PNG, JPEG or SVG as it is displayed, or None."""
    b = f.read_bytes()
    if f.suffix.lower() == ".png":
        return struct.unpack(">II", b[16:24])
    if f.suffix.lower() in (".jpg", ".jpeg"):
        for marker, start, _ in jpeg_segments(b):
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", b[start + 1:start + 5])
                return w, h
    if f.suffix == ".svg":
        m = re.search(rb'<svg[^>]*\bviewBox="([^"]+)"', b)
        if m:
            _, _, w, h = (float(n) for n in re.split(rb"[\s,]+", m[1].strip()))
            return w, h
    return None


def jpeg_segments(b):
    i = 2
    while i + 4 <= len(b) and b[i] == 0xFF:
        length = struct.unpack(">H", b[i + 2:i + 4])[0]
        yield b[i + 1], i + 4, i + 2 + length
        if b[i + 1] == 0xDA:
            return
        i += 2 + length


# EXIF tags that say something about the camera, the moment or the place
PRIVATE = {0x010F: "camera make", 0x0110: "camera model", 0x8825: "GPS location", 0x9003: "time taken", 0x9004: "time taken",
           0xA430: "owner name", 0xA431: "camera serial number", 0xA434: "lens", 0xA435: "lens serial number", 0x927C: "maker notes"}


def exif(b):
    """The names of the private tags in a block of EXIF."""
    order, found = {b"II": "<", b"MM": ">"}.get(b[:2]), set()
    if not order:
        return {"unreadable EXIF"}

    def read(at, depth=0):
        if depth > 2 or at + 2 > len(b):
            return
        for n in range(struct.unpack_from(order + "H", b, at)[0]):
            entry = at + 2 + 12 * n
            if entry + 12 > len(b):
                return
            tag, _, _, value = struct.unpack_from(order + "HHII", b, entry)
            if tag in PRIVATE:
                found.add(PRIVATE[tag])
            if tag == 0x8769:                       # the main EXIF block hangs off the first one
                read(value, depth + 1)
    if len(b) >= 8:
        read(struct.unpack_from(order + "I", b, 4)[0])
    return found


def xmp(b):
    names = {b"SerialNumber": "camera serial number", b"tiff:Model": "camera model", b"tiff:Make": "camera make",
             b"exif:GPS": "GPS location", b"DateTimeOriginal": "time taken", b"aux:Lens": "lens", b"crs:": "Lightroom settings"}
    return {what for tag, what in names.items() if tag in b}


def metadata(f):
    """What a picture or video gives away about its camera, moment or place."""
    b, found = f.read_bytes(), set()
    kind = f.suffix.lower()
    if kind in (".jpg", ".jpeg"):
        for marker, start, end in jpeg_segments(b):
            if marker == 0xE1 and b[start:start + 6] == b"Exif\0\0":
                found |= exif(b[start + 6:end])
            elif marker == 0xE1:
                found |= xmp(b[start:end])
    if kind == ".png":
        i = 8
        while i + 8 <= len(b):
            length, chunk = struct.unpack(">I4s", b[i:i + 8])
            data = b[i + 8:i + 8 + length]
            if chunk == b"eXIf":
                found |= exif(data)
            if chunk == b"iTXt":
                found |= xmp(data)
            i += 12 + length
    if kind in (".mp4", ".mov"):
        for tag, what in ((b"\xa9xyz", "location"), (b"com.apple.quicktime.location", "location"),
                          (b"com.apple.quicktime.model", "camera model"), (b"\xa9mod", "camera model")):
            if tag in b:
                found.add(what)
    return found


def check_page(f, pages):
    name = str(f.relative_to(ROOT))
    base = "/" + name.removesuffix("index.html")
    page = pages[f]
    for line, ref in page.refs:
        target = local(ref, base)
        if not target:
            continue
        found = file_for(target[0])
        if not found:
            problem(f"{name}:{line}", f"{ref} doesn't exist")
        elif target[1] and found in pages and target[1] not in pages[found].ids and target[1] != "top":
            problem(f"{name}:{line}", f"{ref}: there is no id \"{target[1]}\" on that page")
    for line, a in page.imgs:
        where, src = f"{name}:{line}", a.get("src") or ""
        if "alt" not in a:
            problem(where, f"{src} has no alt text (use alt=\"\" for decoration)")
        try:
            w, h = float(a["width"]), float(a["height"])
        except (KeyError, TypeError, ValueError):
            if not urlsplit(src).path.endswith(".svg"):
                problem(where, f"{src} needs a width and height")
            continue
        target = local(src, base)
        real = target and (found := file_for(target[0])) and size(found)
        if real and abs((w / h) / (real[0] / real[1]) - 1) > TOLERANCE:
            problem(where, f"{src} says {w:g} x {h:g}, but the file is {real[0]:g} x {real[1]:g}")
    text = f.read_text(encoding="utf-8")
    if f"stats.{SITE}" in text and "/links.js" not in page.scripts:
        problem(name, "loads the analytics but not /links.js, so its clicks aren't counted")
    for line, a in page.rows:
        if not a.get("data-project"):
            problem(f"{name}:{line}", "project row has no data-project name for the analytics")


def check_css(f):
    text = re.sub(r"/\*.*?\*/", "", f.read_text(encoding="utf-8"), flags=re.S)
    for ref in re.findall(r"""url\(\s*["']?([^"')]+)""", text):
        if ref.startswith(("data:", "#", "%23")):
            continue
        target = local(ref, "/" + str(f.relative_to(ROOT)))
        if target and not file_for(target[0]):
            problem(str(f.relative_to(ROOT)), f"{ref} doesn't exist")


def main():
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                            capture_output=True, check=True, text=True).stdout
    files = [ROOT / n for n in sorted(set(listed.split("\0"))) if n and (ROOT / n).is_file()]
    published = [f for f in files if f.relative_to(ROOT).parts[0] != "archive"]
    pages = {f: Page(f.read_text(encoding="utf-8")) for f in published if f.suffix == ".html"}
    for f in pages:
        check_page(f, pages)
    for f in published:
        if f.suffix == ".css":
            check_css(f)
    media = [f for f in files if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".mp4", ".mov")]
    for f in media:
        found = metadata(f)
        if found:
            problem(str(f.relative_to(ROOT)), f"carries {', '.join(sorted(found))}; strip it with: exiftool -all= {f.name}")
    for p in problems:
        print(p)
    print(f"{len(pages)} pages and {len(media)} pictures and videos checked, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
