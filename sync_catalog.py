#!/usr/bin/env python3
"""Wild Texas Embroidery: SanMar colors, photos and stock for the website color picker.

Reads two SanMar files from the SanMar FTP (SFTP, port 2200):
  SanMar_SDL_N.csv  (nightly)  style, color names, color photos, swatches, sizes
  sanmar_dip.txt    (hourly)   stock by warehouse
and writes one small file per style:  catalog/<STYLE>.json
  {"style":"112","title":"...","updated":"...","colors":[
     {"n":"Black","sw":"<swatch url>","img":"<photo url>","bk":"<back photo url>","sizes":[["OSFA","in"]]}, ...]}
Stock is published as "in", "low" or "out" only, never raw quantities.

Run:  python sync_catalog.py                                (downloads both files)
      python sync_catalog.py --sdl FILE.csv --dip FILE.txt  (files you already have)
      python sync_catalog.py --sdl-cache sdl/SanMar_SDL_N.csv --save-dip dip.txt   (what the hourly job runs)
Login comes from env vars SANMAR_SFTP_USER and SANMAR_SFTP_PASSWORD. Never put them in this file.
"""
import argparse, csv, io, json, os, re, sys, datetime, zipfile

# Styles sold on wildtexasembroidery.com. Caps first, then apparel.
CAPS = "112 112FPR 112PFP 168 168P 220 256 256P 258 323FPC 355 6006 6506 31-069 356 112FPC STC39 STC54 STC38 CP90 CP90L".split()
APPAREL = """1566 1567 18810 CT100615 CTK124 DT6101 DT6111 DT6700 DT6704 F280 F281
J325 J333 L325 L333 MM7104 MM7105 MM7210 MM7214 MM7217 NF0A8FQG NF0A8FQH
NF0A8JEW NF0A8JF0 OR322264 OR322265 S101 S149 SF000 SF500
J317 L317 TLJ317 CT102286 CT104315 J709 L709 CT106433 PC78 CSF635 CT100617 PC78H
CT107107 CT107106 CSW175 CSW176 EB602 EB600""".split()
STYLES = CAPS + APPAREL

LOW_BELOW = 24      # under this many across all warehouses = "low"
HOST, PORT = "ftp.sanmar.com", 2200
SDL_NAMES = ("SanMar_SDL_N.csv", "SanMar_SDL_N.zip")
DIP_NAME = "sanmar_dip.txt"
SWATCH_BASE = "https://cdnm.sanmar.com/swatch/gifs/"     # used only when SanMar gives a bare file name
SIZE_ORDER = ["OSFA", "XS", "S", "S/M", "M", "L", "L/XL", "XL", "2XL", "XXL", "3XL", "4XL", "5XL", "6XL",
              "LT", "XLT", "2XLT", "3XLT", "4XLT"]


def _find(sftp, names):
    """Return the path of the first file in names, looking in the top folder and one level down."""
    top = sftp.listdir(".")
    for n in names:
        if n in top:
            return n
    for d in top:
        try:
            sub = sftp.listdir(d)
        except IOError:
            continue
        for n in names:
            if n in sub:
                return d + "/" + n
    raise FileNotFoundError("none of %s on the SanMar FTP" % (names,))


def _connect():
    import paramiko
    user, pw = os.environ["SANMAR_SFTP_USER"], os.environ["SANMAR_SFTP_PASSWORD"]
    t = paramiko.Transport((HOST, PORT)); t.connect(username=user, password=pw)
    return t, paramiko.SFTPClient.from_transport(t)


def _get(sftp, names):
    path = _find(sftp, names)
    buf = io.BytesIO(); sftp.getfo(path, buf)
    data = buf.getvalue()
    if path.lower().endswith(".zip"):
        z = zipfile.ZipFile(io.BytesIO(data))
        data = z.read([n for n in z.namelist() if n.lower().endswith(".csv")][0])
    return data.decode("latin-1")


def download(sdl_cache=None):
    """Return (sdl_text, dip_text). The big nightly SDL file is reused from sdl_cache when it is there."""
    t, sftp = _connect()
    try:
        if sdl_cache and os.path.exists(sdl_cache):
            sdl = open(sdl_cache, encoding="latin-1").read()
        else:
            sdl = _get(sftp, SDL_NAMES)
            if sdl_cache:
                os.makedirs(os.path.dirname(sdl_cache) or ".", exist_ok=True)
                open(sdl_cache, "w", encoding="latin-1").write(sdl)
        dip = _get(sftp, (DIP_NAME,))
    finally:
        sftp.close(); t.close()
    return sdl, dip


def _url(v, base=""):
    v = (v or "").strip()
    if not v:
        return ""
    if v.startswith("//"):
        return "https:" + v
    if v.startswith("http"):
        return v.replace("http://", "https://", 1)
    return base + v if base else ""


def stock(dip_text, want):
    """(style, color, size) -> total quantity across warehouses."""
    rows = csv.reader(io.StringIO(dip_text), delimiter="|")
    header = next(rows)
    h = [c.strip().upper() for c in header]
    col = lambda n, f: h.index(n) if n in h else f
    iS, iC, iZ, iQ = col("CATALOG_NO", 2), col("CATALOG_COLOR", 3), col("SIZE", 4), col("QUANTITY", 6)
    if "CATALOG_NO" not in h:
        rows = [header] + list(rows)
    qty = {}
    for r in rows:
        if len(r) <= max(iS, iC, iZ, iQ):
            continue
        s = r[iS].strip().upper()
        if s not in want:
            continue
        try:
            q = int(float(r[iQ] or 0))
        except ValueError:
            continue
        k = (s, r[iC].strip().lower(), r[iZ].strip().upper())
        qty[k] = qty.get(k, 0) + max(q, 0)
    return qty


def build(sdl_text, dip_text):
    want = {s.upper() for s in STYLES}
    caps = {s.upper() for s in CAPS}
    qty = stock(dip_text, want)
    styles = {}
    first = sdl_text.split("\n", 1)[0]
    delim = max([",", "|", "\t"], key=first.count)
    reader = csv.DictReader(io.StringIO(sdl_text), delimiter=delim)
    print("SDL: delimiter %r, %d columns: %s" % (delim, len(reader.fieldnames or []), ", ".join(reader.fieldnames or [])))
    extra = matched = 0
    for r in reader:
        if None in r:
            extra += 1      # row has more fields than the header; ignore the extras
        r = {k.strip().upper().replace(" ", ""): (v.strip() if isinstance(v, str) else "")
             for k, v in r.items() if isinstance(k, str)}
        s = r.get("STYLE#", "").upper()
        if s not in want:
            continue
        matched += 1
        if r.get("PRODUCT_STATUS", "").lower().startswith("discontinued"):
            continue
        st = styles.setdefault(s, {"style": s, "title": r.get("PRODUCT_TITLE", ""), "colors": {}})
        name = r.get("COLOR_NAME") or r.get("CATALOG_COLOR") or ""
        if not name:
            continue
        c = st["colors"].setdefault(name, {"n": name, "sw": "", "img": "", "bk": "", "sizes": {}})
        if not c["sw"]:
            c["sw"] = _url(r.get("COLOR_SQUARE_IMAGE"), SWATCH_BASE) or _url(r.get("COLOR_SWATCH_IMAGE"), SWATCH_BASE)
        if not c["img"]:
            first = ("FRONT_FLAT_IMAGE_URL", "FRONT_MODEL_IMAGE_URL") if s in caps else ("FRONT_MODEL_IMAGE_URL", "FRONT_FLAT_IMAGE_URL")
            for f in first + ("COLOR_PRODUCT_IMAGE", "PRODUCT_IMAGE"):
                u = _url(r.get(f))
                if u:
                    c["img"] = u; break
        if not c["bk"]:          # back photo, for the product page gallery
            back = ("BACK_FLAT_IMAGE_URL", "BACK_MODEL_IMAGE_URL") if s in caps else ("BACK_MODEL_IMAGE_URL", "BACK_FLAT_IMAGE_URL")
            for f in back:
                u = _url(r.get(f))
                if u:
                    c["bk"] = u; break
        size = (r.get("SIZE") or "OSFA").upper()
        # match stock by full color name or SanMar's short color code
        q = qty.get((s, name.lower(), size))
        if q is None:
            q = qty.get((s, r.get("SANMAR_MAINFRAME_COLOR", "").lower(), size))
        c["sizes"][size] = "unknown" if q is None else ("out" if q == 0 else ("low" if q < LOW_BELOW else "in"))
    print("SDL: %d rows for our styles, %d rows had extra fields" % (matched, extra))
    rank = lambda z: SIZE_ORDER.index(z) if z in SIZE_ORDER else 99
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    out = {}
    for s, st in styles.items():
        colors = []
        for c in sorted(st["colors"].values(), key=lambda c: c["n"].lower()):
            c["sizes"] = [[z, v] for z, v in sorted(c["sizes"].items(), key=lambda kv: rank(kv[0]))]
            colors.append(c)
        out[s] = {"style": s, "title": st["title"], "updated": now, "colors": colors}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sdl"); ap.add_argument("--dip"); ap.add_argument("--out", default="site/catalog")
    ap.add_argument("--sdl-cache", help="keep the nightly SDL file here and reuse it")
    ap.add_argument("--save-dip", help="also save the downloaded stock file here (for sync_inventory.py)")
    a = ap.parse_args()
    if a.sdl and a.dip:
        sdl = open(a.sdl, encoding="latin-1").read(); dip = open(a.dip, encoding="latin-1").read()
    else:
        sdl, dip = download(a.sdl_cache)
    if a.save_dip:
        open(a.save_dip, "w", encoding="latin-1").write(dip)
    data = build(sdl, dip)
    if len(data) < len(STYLES) // 2:          # never publish an empty or broken set
        sys.exit("Only %d of %d styles found; not writing. Found: %s" % (len(data), len(STYLES), sorted(data)))
    os.makedirs(a.out, exist_ok=True)
    for s, d in data.items():
        json.dump(d, open(os.path.join(a.out, re.sub(r"[^A-Z0-9-]", "_", s) + ".json"), "w"), separators=(",", ":"))
    missing = sorted({x.upper() for x in STYLES} - set(data))
    json.dump({"updated": next(iter(data.values()))["updated"], "styles": sorted(data), "missing": missing},
              open(os.path.join(a.out, "index.json"), "w"), separators=(",", ":"))
    print("wrote %d styles to %s; missing: %s" % (len(data), a.out, missing or "none"))
