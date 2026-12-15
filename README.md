# LebNet Profile Intelligence — Community Viewer

A browser-only viewer and review tool for saved LebNet community enrichment records. It displays member directories, work and education histories, estimated durations, industries, skills, and source-data quality. It does not fetch new records, spend API credits, or require a running Python backend.

## Open the viewer

Open the GitHub Pages site, or open `index.html` from a downloaded copy. Click **Open community data** and select your authorized community viewer JSON file. You can load multiple community files and switch between them in the dropdown. The fictional demo shows the interface with no private data. An authorized private unlocking link automatically loads an encrypted Boston snapshot; its decryption key is in the URL fragment and is never included in this repository. Imported records remain in the open tab; re-open the file after refreshing or closing it.

**Privacy:** Do not commit real community exports, databases, profile JSON, or credentials to this public repository. The viewer runs locally in the browser with no API or data upload. A separate private JSON file must be supplied to each authorized reviewer. The fictional data is not a real member profile.

## Export confirmed skills into the original Hivebrite template

1. Open the community JSON (or your private unlocking link).
2. Open each member's **Skills** tab, paste their actual LinkedIn skills, and click **Confirm reviewed skills**. Provider-reported and inferred skills remain intact. Reviews live only in the current browser tab.
3. Click **Export community (.xlsx)** and select the original Hivebrite user-export workbook for that community (the supplied template has one sheet and 143 columns).
4. Download the new `*_Confirmed_Skills.xlsx` file.

The exporter matches the complete roster by the exact **ID** column, not row order or the sidebar filter. It rejects missing, extra or duplicate member IDs. The original sheets, columns, rows, styling and other member values are retained. Only the `_e5916520_Skills` column is updated: confirmed lists are comma-separated, and unreviewed members have blank skills cells. You must confirm at least one member before exporting. The original file is never modified or uploaded; processing takes place in the browser. Use a recent browser that supports ZIP deflate decompression.

**Before importing:** blank skills may clear existing skills depending on Hivebrite's import settings. Check the import preview and make sure blanks are handled as intended before updating live profiles. Keep the original file as a backup. This skills-only operation does not change employment, education or any other field.

## Download the detailed review report

Click **Export review report** for the separate nine-sheet audit workbook: the 143-column Hivebrite-shaped **Sheet**, **Members**, **Experience**, **Education**, **Skills**, **Languages**, **Certifications**, **Source data**, and **Read me**. This includes all source histories and reported/inferred skills, but only manually confirmed lists appear in the Hivebrite-shaped skills column. It excludes incomplete work/education records from that shaped sheet. The report is for review, not a replacement Hivebrite import: unavailable source fields may be blank. Both exports include the full selected community, regardless of sidebar filtering.

## Update the displayed community

After collecting or restoring profiles in the original desktop application, copy its `local_data` folder next to the desktop code, or point the offline export script at the existing data directory:

```bat
cd desktop
py -m pip install -r requirements.txt
py export_viewer.py --data-dir local_data --community "Boston Community" --output Boston_Community_Viewer_Data.json
```

This is an offline conversion only: it matches the workbook and saved SQLite records, preserving full normalized work and education histories. It does not start a web server or make API calls. Open the resulting JSON in the static viewer. Do not add the JSON to Git.

## Repository structure

- `index.html`, `style.css`, `app.js`, `export.js`, `template-export.js`: browser-only review dashboard for GitHub Pages.
- `desktop/`: original V12 desktop source, optional offline export utility, and fictional fixtures/tests. No live data or keys are included.

For the former Python collection workflow, see [desktop documentation](desktop/README.md). The online viewer does not fetch new records or write to Hivebrite. It can download a browser-local Excel review workbook.

## Protected automatic viewing

A public visitor without the private unlocking link sees only the fictional demonstration. A private link uses AES-256-GCM authenticated encryption with a randomly generated key. The browser fetches only ciphertext from the same origin and decrypts it in memory. No credentials or plaintext member data are published. Treat the full unlocking link like a password: anyone possessing it can read the snapshot, and a leaked key cannot revoke access to copies already downloaded. Click Clear data to reset the viewer and remove the unlocking key from the address bar. The repository contains encrypted data parts only; authorized recipients should share the link privately.

## Export checks

Run `node tests/template-export.test.js` to validate the original-workbook skills-only export and roster matching. Run `node tests/export.test.js` for the synthetic test of date gating, skills review mapping, roster coverage and XLSX generation. The optional `tests/browser.test.js` checks UI interaction and download with Playwright and an installed Chromium browser. No test accesses real member data.

## HarvestAPI skill accuracy

Newly collected or re-imported raw HarvestAPI results use only the top-level `skills` section. The collector checks the unique list against `sectionTotals.skills`. Related top, experience and education skills remain separate. A matching count means the provider returned the expected number of skills, not that skills are independently verified or endorsed. Old normalized snapshots have mixed skills and are marked for re-import. Re-import existing Apify run JSON in the desktop application to correct saved results without running the actor again; raw files should remain private. The browser export still requires explicit manual skills review.
