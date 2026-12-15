# LebNet Profile Intelligence
**Community Enrichment Studio — V12**

A local Python application designed to streamline the enrichment of professional member profiles exported from Hivebrite. It supports multiple communities, preserves collected profiles between sessions, and prepares enriched workbooks for review and re-import.

## Features
- Upload and switch between community Excel workbooks.
- Fetch professional profile data from supported external data providers (using authorized API access, not a LinkedIn password).
- Review career and education histories, summaries, skills, industries, and calculated durations.
- Match profiles against member names and LinkedIn URLs, flag incomplete or ambiguous results, and avoid re-collecting saved profiles.
- Save collection progress in a local SQLite database and export an Excel workbook plus full histories and recovery files.
- Limit collection requests and configured credit or spending budgets.

## Run on Windows
1. Install Python 3.10 or newer.
2. Clone/download this repository and open the folder.
3. Double-click `run_windows.bat`. Alternatively, in Command Prompt:

```bat
py -m pip install -r requirements.txt
py server.py
```

The local dashboard opens automatically in your browser. The terminal prints its localhost address; keep the terminal running. Stop the server with Ctrl+C. On macOS/Linux use `python3` in place of `py`.

## Offline demonstration
No token, paid service, or real member data is required.

```bat
py synthetic_fixtures.py
```

Upload `demo/Demo_Community.xlsx` in the dashboard. One fictional profile is already available for review. The other fictional rows are placeholders; **do not fetch them through a live provider**. The enriched demo workbook can also be used to demonstrate the recovery workflow.

Run the automated tests separately:

```bat
py -m unittest discover -v
```

The tests use generated fictional workbooks and mocked provider responses, so they do not spend API credits.

## Real community workflow (authorized users only)
1. Export a Hivebrite community workbook (.xlsx).
2. In the dashboard, select the community and upload the workbook. The required identity headers are `ID`, `First name`, `Last name`, and `LinkedIn profile url`.
3. Restore the matching recovery JSON or local database if continuing prior work.
4. Select a supported provider and supply your own authorized API key. Check its current rate limits, credit balance, pricing and applicable data-use terms. Start with a small collection limit.
5. Inspect the activity log, identity matches, missing fields and data quality before exporting.
6. Export the enriched workbook or complete ZIP. Review all changes against Hivebrite's current import requirements before re-importing.

### Supported provider adapters
- Coresignal
- People Data Labs
- Enrich Layer
- CrustAPI via Apify
- HarvestAPI via Apify

Provider accounts and keys are not included. Access, pricing, availability and field completeness depend on the provider. The application is not an unlimited free data service. It does not guarantee a complete copy of LinkedIn profiles; missing or unverified details are not invented.

### Data and duration limitations
The original workbook is preserved. Existing populated fields are protected unless overwrite is explicitly enabled. Experience and education durations combine non-overlapping date intervals; uncertain or missing dates are identified. Full histories are preserved in the local cache and exported JSON/CSV. A Hivebrite workbook with only `Last Job` and `Last Education` columns cannot represent multiple histories; those additional entries are provided separately. A partial Excel-only restore cannot recover full histories or exact durations.

## Project structure
| File | Responsibility |
| --- | --- |
| `server.py` | Local HTTP API, collection orchestration, import/export |
| `dashboard.html` | Member directory and profile review interface |
| `providers.py` | Provider adapters and normalization |
| `enrichment.py` | Identity matching, profile normalization, duration calculation |
| `crustapi.py`, `harvestapi.py` | Apify provider adapters |
| `storage.py` | SQLite state and cache |
| `excel_export.py`, `excel_recovery.py` | Hivebrite workbook mapping and progress recovery |
| `synthetic_fixtures.py`, `test_*.py` | Fictional demo data generator and offline tests |

## Privacy and deployment
This is a localhost application, not a hosted website or GitHub Pages deployment. The repository contains source code and fictional demo data only. Keep real member exports, provider responses, API keys, and the local database out of version control. Use only data that you are authorized to process and share. The included Git ignore rules are a safeguard, not a replacement for reviewing staged files. For real data, follow LebNet's data-management requirements and the relevant providers' permissions and terms.

## HarvestAPI skills validation

The collector now reads only the dedicated `skills` array and compares its unique entries with `sectionTotals.skills`. `topSkills`, employment skills and education skills are kept as separate related lists. Count mismatches, absent totals, invalid entries and legacy mixed records are withheld from the Hivebrite skills column in the desktop export, even if the inferred-skills option is selected. A matching count is not an endorsement or independent LinkedIn verification.

To repair already-collected profiles without spending credits, open the relevant past run in Apify Console, choose Output → Export → JSON, and import the **raw** result into the desktop application. This invokes the new normalizer rather than reusing the mixed historical skills list. Export a new viewer snapshot after re-import; do not publish raw member data or API credentials. Existing profiles from other providers are not automatically replaced.
