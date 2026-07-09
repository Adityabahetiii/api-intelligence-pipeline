import csv
import os
import sys
import json

INPUT_CSV = "output/research.csv"
OUTPUT_REPORT = "output/verification_report.json"

REQUIRED_FIELDS = [
    "category",
    "one_line_description",
    "auth_method",
    "self_serve_or_gated",
    "api_type",
    "api_scope",
    "mcp_support",
    "buildability",
    "main_blocker",
    "evidence_url",
]

VALID_SELF_SERVE = {"Self-serve", "Gated", "Contact Sales"}
VALID_API_TYPE = {"REST", "GraphQL", "RPC", "SOAP", "Other"}
VALID_MCP = {"Yes", "No", "Unknown"}
VALID_BUILDABILITY = {"High", "Medium", "Low"}


def verify_row(row):
    """Schema-level checks only: is every field present and well-formed?
    This does NOT check factual correctness — that's accuracy_checker.py's job."""
    issues = []

    if row.get("status") != "success":
        issues.append(f"status is '{row.get('status')}' (error: {row.get('error')})")
        return issues

    for field in REQUIRED_FIELDS:
        value = (row.get(field) or "").strip()
        if not value:
            issues.append(f"missing field: {field}")

    if row.get("self_serve_or_gated") not in VALID_SELF_SERVE:
        issues.append(f"invalid self_serve_or_gated: {row.get('self_serve_or_gated')}")

    if row.get("api_type") not in VALID_API_TYPE:
        issues.append(f"invalid api_type: {row.get('api_type')}")

    if row.get("mcp_support") not in VALID_MCP:
        issues.append(f"invalid mcp_support: {row.get('mcp_support')}")

    if row.get("buildability") not in VALID_BUILDABILITY:
        issues.append(f"invalid buildability: {row.get('buildability')}")

    evidence_url = row.get("evidence_url", "") or ""
    if not evidence_url.startswith("http"):
        issues.append(f"invalid evidence_url: {evidence_url}")

    return issues


def verify_file(path):
    results = []
    if not os.path.exists(path):
        print(f"Input file not found: {path}")
        sys.exit(1)

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            issues = verify_row(row)
            results.append({
                "app_name": row.get("app_name"),
                "valid": len(issues) == 0,
                "issues": issues,
            })

    total = len(results)
    valid = sum(1 for r in results if r["valid"])
    invalid = total - valid

    report = {
        "total_apps": total,
        "valid_apps": valid,
        "invalid_apps": invalid,
        "valid_rate": round(valid / total, 4) if total else 0,
        "details": results,
    }

    os.makedirs(os.path.dirname(OUTPUT_REPORT), exist_ok=True)
    with open(OUTPUT_REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"Verified {total} apps: {valid} schema-valid, {invalid} schema-invalid")
    print(f"Report written to {OUTPUT_REPORT}")
    print("Note: this checks completeness/shape only. Run accuracy_checker.py for factual accuracy.")
    return report


if __name__ == "__main__":
    verify_file(INPUT_CSV)
