"""Generate fictional Hivebrite-shaped workbooks for offline demonstration and tests."""
from pathlib import Path
import openpyxl
from excel_export import URL, JOB, EDU, YEARS, SKILLS

def make_test_workbooks(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    headers = ["ID", "First name", "Last name", URL, "Summary", "Headline",
               YEARS, SKILLS, "Industries:Industries", *JOB.values(), *EDU.values()]
    headers += [f"Demo optional field {i}" for i in range(143-len(headers))]
    w = openpyxl.Workbook()
    s = w.active
    s.title = "Members"
    s.append(headers)
    for i in range(1,216):
        name = "Demo" if i == 1 else f"Fictional{i:03}"
        alias = "lebnet-synthetic-demo-member" if i == 1 else f"lebnet-fictional-demo-{i:03}"
        s.append([i, name, "Member", f"https://www.linkedin.com/in/{alias}" if i <= 147 else None] + [None]*(len(headers)-5) + [""])
    # Preserve the complete column layout for integration tests.
    base = directory / "Demo_Community.xlsx"
    w.save(base)
    for row in range(2,39):
        s.cell(row, headers.index("Summary")+1, "Synthetic enriched sample.")
        s.cell(row, headers.index(JOB["organization"])+1, "Example Technology")
        s.cell(row, headers.index(JOB["position"])+1, "Engineer")
    enriched = directory / "Demo_Community_Enriched.xlsx"
    w.save(enriched)
    w.close()
    return base, enriched

if __name__ == "__main__":
    base, enriched = make_test_workbooks(Path(__file__).resolve().parent / "demo")
    print(f"Generated fictional workbook: {base}")
    print(f"Generated fictional enriched workbook: {enriched}")
    print("For offline demonstration only. Do not send these fake identities to live providers.")
