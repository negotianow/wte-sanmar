# Wild Texas Embroidery: SanMar data for the website

Every hour this repo pulls Tahanee's SanMar files over SFTP and publishes two things with GitHub Pages:

| File | Used by | What's in it |
|---|---|---|
| `inventory.json` | "Stock check" box on apparel pages | In / low / out for every style, color and size |
| `catalog/<STYLE>.json` | Color picker on product pages | Color names, swatches, color photos, sizes, in / low / out |

Only stock levels (in, low, out) are published. No quantities, prices or login details ever leave SanMar.

## Setup (done Dec 3, 2026)

- Repo: `negotianow/wte-sanmar` (public, so Pages is free). Owned by NegotiaNow, which maintains the site.
- **Settings > Secrets and variables > Actions** holds `SANMAR_SFTP_USER` and `SANMAR_SFTP_PASSWORD`
  (from the one-time Bitwarden link SanMar sent). Never put them in a file, a text or an email.
- **Settings > Pages > Source: GitHub Actions.**
- Data lives at `https://negotianow.github.io/wte-sanmar/catalog/index.json` and
  `https://negotianow.github.io/wte-sanmar/inventory.json`.
- To run it now: **Actions > SanMar data > Run workflow.**

The website turns the picker on with two pieces in its head code:

```html
<script>window.WTE_CATALOG_BASE='https://negotianow.github.io/wte-sanmar/catalog/';</script>
<!-- then the wte-picker block from picker.html -->
```

Until that line exists, the picker does nothing and the product pages work exactly as they do now.

If the SanMar password changes, update `SANMAR_SFTP_PASSWORD` in the repo secrets. Nothing else changes.

To hand the repo to Wild Texas later: **Settings > General > Transfer ownership**. After the move, check
that both secrets are still there and Pages is still on. The data address changes to the new owner's name,
so update the head code line.

## How it runs

- `sync_catalog.py` downloads `SanMar_SDL_N.csv` once a day (cached) and `sanmar_dip.txt` every hour,
  and writes `catalog/<STYLE>.json` plus `catalog/index.json`. It refuses to publish if fewer than half
  the styles are found, so a bad SanMar file never wipes the site's colors.
- `sync_inventory.py` reuses the same stock file and writes `inventory.json`.
- The picker hides stock labels if the data is more than 4 days old, and falls back to the normal page
  if a style has no data.
- GitHub pauses hourly jobs in a public repo after 60 days with no commits. The job adds an empty
  commit once a month so it keeps running.

## Styles

Caps: 112, 112FPR, 112PFP, 168, 168P, 220, 256, 256P, 258, 323FPC, 355, 6006, 6506, 31-069.
Branded Bills and Zapped are not SanMar brands; they stay "order by request".

Apparel: 1566, 1567, 18810, CT100615, CTK124, DT6101, DT6111, DT6700, DT6704, F280, F281, J325, J333,
L325, L333, MM7104, MM7105, MM7210, MM7214, MM7217, NF0A8FQG, NF0A8FQH, NF0A8JEW, NF0A8JF0, OR322264,
OR322265, S101, S149, SF000, SF500.

To add a style: add it to `CAPS` or `APPAREL` in `sync_catalog.py` (and `STYLES` in `sync_inventory.py`),
and add its product page to `MAP` in the picker code.

## First real run: things to check

- `index.json` > `missing`: any style SanMar doesn't carry (YP Classics and Otto may be missing).
- Open one cap and one apparel file and click a `sw` and an `img` link. SanMar sometimes gives
  swatches as bare file names; the script assumes `https://cdnm.sanmar.com/swatch/gifs/`. If those
  links 404, change `SWATCH_BASE` in `sync_catalog.py`.
