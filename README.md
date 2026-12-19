# LebNet Profile Intelligence — Community Viewer

A browser-only viewer and review tool for saved LebNet community enrichment records. It displays member directories, work and education histories, estimated durations, industries, skills, and source-data quality. It does not fetch new records, spend API credits, or require a running Python backend.

## Open the viewer

Open the GitHub Pages site, or open `index.html` from a downloaded copy. Click **Open community data** and select your authorized community viewer JSON file. You can load multiple community files and switch between them in the dropdown. The fictional demo shows the interface with no private data. An authorized private unlocking link automatically loads an encrypted Boston snapshot; its decryption key is in the URL fragment and is never included in this repository. Imported records remain in the open tab; re-open the file after refreshing or closing it.

**Privacy:** Do not commit real community exports, databases, profile JSON, or credentials to this public repository. The viewer runs locally in the browser with no API or data upload. A separate private JSON file must be supplied to each authorized reviewer. The fictional data is not a real member profile.

## Manually review missing or incorrect data

Every roster member, including those with a failed or missing API profile, has a **Manual review** tab. Select a member in the sidebar and:

- Confirm individual headline, summary, industries, years-of-experience category, city, state/region or country values.
- Add or correct work and education records, including start and end month/year. Existing source records can be selected for correction; original source data remains unchanged.
- Confirm an explicitly ongoing record only when its current status is known. Unknown dates are not interpreted as Present. A latest record requires both verified months or an explicitly ongoing end; incomplete or older records can be confirmed for the audit report only.
- Add missing languages, certifications and skills. Languages and certifications have no matching columns in the supplied Hivebrite template, so they go to the separate review report.
- Confirm each field/record before moving to another section. Reset removes the manual confirmation, not the source data. The viewer overlays confirmed entries and recalculates known months from complete dates when the work/education history is corrected; it never silently confirms a calculated category.

All manual and skill confirmations remain private and in the current browser tab, scoped to the selected community and member ID. Export before refreshing or clearing the tab. No API rerun is needed.

## Export confirmed data into the original Hivebrite template

1. Open your original community JSON (or private unlocking link).
2. Confirm skills in **Skills** and/or fields and records in **Manual review**.
3. Click **Export reviewed members (.xlsx)** to choose a number from 1 up to the eligible reviewed-member count, or select **Export all reviewed members**. For the entire community (including unreviewed rows), click **Export community (.xlsx)** instead. Both actions ask for the corresponding original full, single-sheet Hivebrite user-export XLSX and preserve its sheet name, headers, column order, row values and formatting outside confirmed fields. Limited exports select the first eligible reviewed members in directory order, regardless of the sidebar filter. No diagnostic worksheets are added.
4. Download the new `*_Confirmed_Data.xlsx` (manual data included) or `*_Confirmed_Skills.xlsx` (skills only).

The exporter matches the complete roster by the exact **ID** column and rejects missing, extra or duplicate member IDs. It preserves original sheet layout, styling and other member values. A limited export includes exactly the selected member rows plus the header, removes excluded rows and unused shared strings, and renumbers retained rows without changing their values or styles. Partial template export requires a plain single-sheet Hivebrite workbook without formulas, tables or linked objects. It updates only confirmed manual profile fields, one explicitly selected latest work record and one latest education record per member, and confirmed skills. When a latest record is confirmed for Hivebrite, its corresponding block is replaced; optional blank fields in that block are cleared and only explicitly ongoing records receive a blank end date. Dates use YYYY-MM-01 as the original template format, not an independently verified day.

When at least one included member's skills has been confirmed, only those skills populate the skills column and unreviewed skills are blank. A manual-only export with no skill confirmations leaves the original skills cells untouched. **Check how Hivebrite handles blank cells in the import preview before uploading.** The original workbook is never modified or uploaded; use a recent browser with ZIP deflate decompression.

## Download the detailed review report

Click **Download audit report (not for import)** at the bottom of the application for all source histories, languages, certifications, reported/inferred skills and the **Manual confirmations** worksheet (when applicable). This worksheet includes manually added or corrected records with their intended export destination. The Hivebrite-shaped worksheet contains the confirmed manual fields and confirmed skills, including for unfetched members. Other source sheets remain unchanged. The report is for internal review only, not a replacement Hivebrite import. Its filename includes AUDIT_NOT_FOR_HIVEBRITE. Use the original single-sheet exports above for Hivebrite. The audit offers all-members or limited-reviewed-members selection, regardless of sidebar filtering. The audit report also counts members with history-only manual confirmations as reviewed; every worksheet in a limited report contains only selected members.

## Update the displayed community

After collecting or restoring profiles in the original desktop application, copy its `local_data` folder next to the desktop code, or point the offline export script at the existing data directory:

```bat
cd desktop
py -m pip install -r requirements.txt
py export_viewer.py --data-dir local_data --community "Boston Community" --output Boston_Community_Viewer_Data.json
```

This is an offline conversion only: it matches the workbook and saved SQLite records, preserving full normalized work and education histories. It does not start a web server or make API calls. Open the resulting JSON in the static viewer. Do not add the JSON to Git.

## Repository structure

- `index.html`, `style.css`, `app.js`, `export.js`, `manual-review.js`, `template-export.js`: browser-only review dashboard for GitHub Pages.
- `desktop/`: original V12 desktop source, optional offline export utility, and fictional fixtures/tests. No live data or keys are included.

For the former Python collection workflow, see [desktop documentation](desktop/README.md). The online viewer does not fetch new records or write to Hivebrite. It can download a browser-local Excel review workbook.

## Protected automatic viewing

A public visitor without the private unlocking link sees only the fictional demonstration. A private link uses AES-256-GCM authenticated encryption with a randomly generated key. The browser fetches only ciphertext from the same origin and decrypts it in memory. No credentials or plaintext member data are published. Treat the full unlocking link like a password: anyone possessing it can read the snapshot, and a leaked key cannot revoke access to copies already downloaded. Click Clear data to reset the viewer and remove the unlocking key from the address bar. The repository contains encrypted data parts only; authorized recipients should share the link privately.

## Export checks

Run `node tests/row-export.test.js` to verify exact row counts, retained IDs and shared-string pruning. Run `node tests/manual-ui.test.js` to exercise confirmation and download handlers in a simulated DOM. Run `node tests/manual-review.test.js` to validate manual records, dates, unfetched members and safe template updates. Run `node tests/template-export.test.js` to validate the original-workbook skills-only export and roster matching. Run `node tests/export.test.js` for the synthetic test of date gating, skills review mapping, roster coverage and XLSX generation. The optional `tests/browser.test.js` checks UI interaction and download with Playwright and an installed Chromium browser. No test accesses real member data.

## HarvestAPI skill accuracy

Newly collected or re-imported raw HarvestAPI results use only the top-level `skills` section. The collector checks the unique list against `sectionTotals.skills`. Related top, experience and education skills remain separate. A matching count means the provider returned the expected number of skills, not that skills are independently verified or endorsed. Old normalized snapshots have mixed skills and are marked for re-import. Re-import existing Apify run JSON in the desktop application to correct saved results without running the actor again; raw files should remain private. The browser export still requires explicit manual skills review.
