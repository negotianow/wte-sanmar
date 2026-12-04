#!/usr/bin/env python3
"""Wild Texas Embroidery: SanMar stock for the website.

Pulls SanMar's hourly inventory file (sanmar_dip.txt) over SFTP, keeps only the
styles sold on the site, and writes inventory.json: for every style, color and
size, a stock level of "in", "low" or "out". No raw quantities are published.

Run:  python sync_inventory.py                 (downloads with SFTP)
      python sync_inventory.py --dip FILE      (uses a file you already have)
SFTP login comes from env vars SANMAR_SFTP_USER (her SanMar customer number)
and SANMAR_SFTP_PASSWORD. Never put them in this file.
"""
import argparse, csv, io, json, os, sys, datetime

# Styles on wildtexasembroidery.com (Jackets & Vests + Hoodies & Crewnecks).
STYLES = """1566 1567 18810 CT100615 CTK124 DT6101 DT6111 DT6700 DT6704 F280 F281
J325 J333 L325 L333 MM7104 MM7105 MM7210 MM7214 MM7217 NF0A8FQG NF0A8FQH
NF0A8JEW NF0A8JF0 OR322264 OR322265 S101 S149 SF000 SF500
J317 L317 TLJ317 CT102286 CT104315 J709 L709 CT106433 PC78 CSF635 CT100617 PC78H
CT107107 CT107106 CSW175 CSW176 EB602 EB600""".split()

LOW_BELOW = 24   # under this many across all warehouses = "low"
SFTP_HOST, SFTP_PORT, DIP_NAME = "ftp.sanmar.com", 2200, "sanmar_dip.txt"
SIZE_ORDER = ["XS","S","M","L","XL","2XL","3XL","4XL","5XL","6XL","LT","XLT","2XLT","3XLT","4XLT","OSFA"]

def download():
    import paramiko
    user, pw = os.environ["SANMAR_SFTP_USER"], os.environ["SANMAR_SFTP_PASSWORD"]
    t = paramiko.Transport((SFTP_HOST, SFTP_PORT)); t.connect(username=user, password=pw)
    sftp = paramiko.SFTPClient.from_transport(t)
    path = DIP_NAME
    if DIP_NAME not in sftp.listdir("."):          # some accounts keep files in a folder
        for d in sftp.listdir("."):
            try:
                if DIP_NAME in sftp.listdir(d): path = d + "/" + DIP_NAME; break
            except IOError: pass
    buf = io.BytesIO(); sftp.getfo(path, buf); sftp.close(); t.close()
    return buf.getvalue().decode("latin-1")

def build(text):
    want = {s.upper() for s in STYLES}
    rows = csv.reader(io.StringIO(text), delimiter="|")
    header = next(rows)
    h = [c.strip().upper() for c in header]
    def col(name, fallback):
        return h.index(name) if name in h else fallback
    iS, iC, iZ, iQ = col("CATALOG_NO", 2), col("CATALOG_COLOR", 3), col("SIZE", 4), col("QUANTITY", 6)
    if "CATALOG_NO" not in h:          # file came without a header row
        rows = [header] + list(rows)
    qty = {}
    for r in rows:
        if len(r) <= max(iS, iC, iZ, iQ): continue
        style = r[iS].strip().upper()
        if style not in want: continue
        try: q = int(float(r[iQ] or 0))
        except ValueError: continue
        key = (style, r[iC].strip(), r[iZ].strip().upper())
        qty[key] = qty.get(key, 0) + max(q, 0)      # add up all warehouses
    out = {}
    for (s, c, z), q in qty.items():
        out.setdefault(s, {}).setdefault(c, {})[z] = "out" if q == 0 else ("low" if q < LOW_BELOW else "in")
    rank = lambda z: SIZE_ORDER.index(z) if z in SIZE_ORDER else 99
    for s in out:
        out[s] = {c: dict(sorted(out[s][c].items(), key=lambda kv: rank(kv[0]))) for c in sorted(out[s])}
    missing = sorted(want - set(out))
    return {"updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
            "source": "SanMar", "styles": out, "missing": missing}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dip"); ap.add_argument("--out", default="inventory.json")
    a = ap.parse_args()
    text = open(a.dip, encoding="latin-1").read() if a.dip else download()
    data = build(text)
    if len(data["styles"]) < len(STYLES) // 2:      # don't publish an empty or broken file
        sys.exit("Only %d of %d styles found; not writing. Missing: %s" % (len(data["styles"]), len(STYLES), data["missing"]))
    json.dump(data, open(a.out, "w"), separators=(",", ":"))
    print("wrote", a.out, len(data["styles"]), "styles; missing:", data["missing"] or "none")
