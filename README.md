# LebNet Profile Intelligence — Community Viewer

A browser-only, read-only viewer for saved LebNet community enrichment records. It displays member directories, work and education histories, estimated durations, industries, skills, and source-data quality. It does not fetch new records, spend API credits, or require a running Python backend.

## Open the viewer

Open the GitHub Pages site, or open `index.html` from a downloaded copy. Click **Open community data** and select your authorized community viewer JSON file. You can load multiple community files and switch between them in the dropdown. The fictional demo shows the interface with no private data. Imported records remain in the open tab; re-open the file after refreshing or closing it.

**Privacy:** Do not commit real community exports, databases, profile JSON, or credentials to this public repository. The viewer runs locally in the browser with no API or data upload. A separate private JSON file must be supplied to each authorized reviewer. The fictional data is not a real member profile.

## Update the displayed community

After collecting or restoring profiles in the original desktop application, copy its `local_data` folder next to the desktop code, or point the offline export script at the existing data directory:

```bat
cd desktop
py -m pip install -r requirements.txt
py export_viewer.py --data-dir local_data --community "Boston Community" --output Boston_Community_Viewer_Data.json
```

This is an offline conversion only: it matches the workbook and saved SQLite records, preserving full normalized work and education histories. It does not start a web server or make API calls. Open the resulting JSON in the static viewer. Do not add the JSON to Git.

## Repository structure

- `index.html`, `style.css`, `app.js`: browser-only review dashboard for GitHub Pages.
- `desktop/`: original V12 desktop source, optional offline export utility, and fictional fixtures/tests. No live data or keys are included.

For the former Python collection workflow, see [desktop documentation](desktop/README.md). The online viewer intentionally omits fetch and Excel-write functions.
