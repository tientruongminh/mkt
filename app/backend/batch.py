"""Build the shared batch payload for the API and GitLab Pages."""

from .storage import StorageError, VERSION, read_table

REASONS = {
    "not_searched": "Chưa tìm kiếm",
    "not_accessible": "Không truy cập được nguồn",
    "under_review": "Đang rà soát",
    "no_disclosure_found": "Không tìm thấy công bố",
    "not_yet_due": "Chưa đến hạn",
}


def _index(rows, key):
    values = {row[key]: row for row in rows}
    if len(values) != len(rows):
        raise StorageError(f"duplicate {key} in publication")
    return values


def joined(files, marker, reader=None):
    reader = reader or (lambda name: read_table(files, marker, name))
    rows = _index(reader("observations"), "id")
    refs = _index(reader("lineage"), "observation_id")
    docs = _index(reader("documents"), "file_version_id")
    if rows.keys() != refs.keys():
        raise StorageError("observation without unique evidence")
    for obs_id, row in rows.items():
        ref = refs[obs_id]
        doc = docs.get(ref["file_version_id"])
        if doc is None or not 1 <= ref["page"] <= doc["page_count"]:
            raise StorageError("observation points to an invalid PDF version or page")
        yield row, ref, doc

def batch_payload(files, marker, evidence_link, reader=None):
    reader = reader or (lambda name: read_table(files, marker, name))
    resolved = marker["batch_id"]
    companies = _index(reader("companies"), "id")

    def company(company_id):
        if company_id not in companies:
            raise StorageError("publication references an unknown company")
        return companies[company_id]["name"]

    observations = []
    for row, ref, doc in joined(files, marker, reader):
        number = row["value"]
        display = row["display"]
        if number is not None and row["unit"] == "%" and not row["qualifier"]:
            display = str(number).removesuffix(".0").replace(".", ",") + "%"
        evidence_url = evidence_link("observations", row, doc["sha256"], ref["page"])
        observations.append(row | {
            "display": display, "company_name": company(row["company_id"]),
            "source": {
                "document_id": doc["document_id"], "file_version_id": doc["file_version_id"], "sha256": doc["sha256"],
                "title": doc["title"], "publisher": doc["publisher"], "page": ref["page"],
                "quote": ref["quote"], "url": evidence_url,
            },
        })
    empty_cells = [row | {"company_name": company(row["company_id"]), "reason_label": REASONS[row["reason"]]}
                   for row in reader("empty_cells")]
    insights = []
    if "insights" in marker["tables"]:
        for row in reader("insights"):
            evidence_url = evidence_link("insights", row, row["sha256"], row["page"])
            insights.append({
                "id": row["id"], "company_id": row["company_id"], "company_name": company(row["company_id"]),
                "topic_id": row["topic_id"], "topic_label": row["topic_label"],
                "report_period": row["report_period"], "summary": row["summary"],
                "source": {key: row[key] for key in ("file_version_id", "sha256", "title", "publisher",
                                                      "page", "quote")} |
                          {"url": evidence_url},
            })
    return {"schema_version": VERSION, "batch": {"id": resolved, "completed_at": marker["completed_at"]},
            "companies": list(companies.values()), "observations": observations,
            "empty_cells": empty_cells, "insights": insights}

