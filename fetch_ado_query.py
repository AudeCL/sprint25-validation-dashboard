#!/usr/bin/env python3
"""
Extract the Sprint 25 user stories from ADO to CSV, in the same shape as the manual
ADO "Export to CSV" (columns = the query's columns, in the query's order).

The PAT (Work Items: Read) is read from the macOS Keychain:
    security add-generic-password -a "$USER" -s ado-sprint23-pat -w

Usage:  python3 fetch_ado_query.py
"""
import base64
import json
import os
import subprocess
import urllib.request

ORG = "MarsDevTeam"
PROJECT = "EOS"
# No saved Sprint 25 query exists: same filter and columns as the saved
# "OM&eB2B - Release 6 - Sprint 23" query, on the Sprint 25 iteration.
ITERATION = r"EOS\Omni-L2C\Release 6\Sprint 25"
WIQL = (
    "select [System.Id], [System.Title], [System.AssignedTo], [System.State], [System.Tags], "
    "[Custom.UXUIRelated], [Custom.DataRelated], [Custom.TechnicalValidation], [Custom.UXValidation], "
    "[Custom.Datavalidation], [Custom.BusinessValidation], [Microsoft.VSTS.Scheduling.StoryPoints], "
    "[System.Parent], [System.IterationPath] from WorkItems where [System.TeamProject] = 'EOS' and ("
    "[Custom.Stream] = 'OM' and [System.WorkItemType] = 'User Story' and [System.State] <> 'Removed' "
    "and [System.IterationPath] = '%s' or "
    "[Custom.Stream] = 'eB2B Portal' and [System.WorkItemType] = 'User Story' and [System.State] <> 'Removed' "
    "and [System.IterationPath] = '%s') order by [System.AssignedTo]" % (ITERATION, ITERATION)
)
KEYCHAIN_SERVICE = "ado-sprint23-pat"
API = "https://dev.azure.com/%s/%s/_apis" % (ORG, PROJECT)

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "OM&eB2B - Release 6 - Sprint 25.csv")
# Parent ID -> ADO title, so the dashboard can label parents missing from its parentNames map
PARENTS_PATH = os.path.join(HERE, "parent_titles.json")

# Columns build_validation_readiness_html.py relies on — fail loudly if the query loses one
REQUIRED = [
    "ID", "Title", "Assigned To", "State", "Tags", "UX UI Related", "Data Related",
    "Technical Validation", "UX Validation", "Data validation", "Business Validation",
    "Story Points", "Parent",
]


def get_pat():
    return subprocess.run(
        ["security", "find-generic-password", "-a", os.environ["USER"],
         "-s", KEYCHAIN_SERVICE, "-w"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def call(url, pat, body=None):
    auth = base64.b64encode((":" + pat).encode()).decode()
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fmt(value):
    """Render an ADO field value the way the CSV export does."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, dict):  # identity field, e.g. Assigned To
        name, unique = value.get("displayName", ""), value.get("uniqueName", "")
        return "%s <%s>" % (name, unique) if unique else name
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def main():
    pat = get_pat()
    result = call("%s/wit/wiql?api-version=7.0" % API, pat, {"query": WIQL})
    columns = result["columns"]  # [{referenceName, name}, ...]
    names = [c["name"] for c in columns]
    missing = [c for c in REQUIRED if c not in names]
    if missing:
        raise SystemExit("Query is missing expected columns: %s" % ", ".join(missing))

    # The ADO "Export to CSV" always prepends Work Item Type
    if columns[0]["referenceName"] != "System.WorkItemType":
        columns = [{"referenceName": "System.WorkItemType", "name": "Work Item Type"}] + columns
        names = ["Work Item Type"] + names

    ids = [w["id"] for w in result.get("workItems", [])]
    fields = [c["referenceName"] for c in columns]
    by_id = {}
    for i in range(0, len(ids), 200):  # workitemsbatch max 200 ids per call
        batch = call("%s/wit/workitemsbatch?api-version=7.0" % API, pat,
                     {"ids": ids[i:i + 200], "fields": fields})
        for w in batch["value"]:
            by_id[w["id"]] = w

    if not ids:
        raise SystemExit("Query returned 0 work items — refusing to overwrite CSV")

    # Mirror the ADO export byte-for-byte: values quoted except booleans and empties,
    # BOM, no trailing newline
    def cell(value):
        if value is None or value == "":
            return ""
        if isinstance(value, bool):
            return fmt(value)
        return '"%s"' % fmt(value).replace('"', '""')

    rows = [",".join(names)]
    for wid in ids:  # keep the query's sort order
        flds = by_id[wid]["fields"]
        rows.append(",".join(cell(wid if r == "System.Id" else flds.get(r)) for r in fields))
    tmp = CSV_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        f.write("\n".join(rows))
    os.replace(tmp, CSV_PATH)
    print("Extracted %d work items to %s" % (len(ids), os.path.basename(CSV_PATH)))

    parent_ids = sorted({w["fields"]["System.Parent"] for w in by_id.values() if w["fields"].get("System.Parent")})
    titles = {}
    for i in range(0, len(parent_ids), 200):
        batch = call("%s/wit/workitemsbatch?api-version=7.0" % API, pat,
                     {"ids": parent_ids[i:i + 200], "fields": ["System.Title"]})
        for w in batch["value"]:
            titles[str(w["id"])] = w["fields"].get("System.Title", "")
    tmp = PARENTS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(titles, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, PARENTS_PATH)
    print("Fetched %d parent titles" % len(titles))


if __name__ == "__main__":
    main()
