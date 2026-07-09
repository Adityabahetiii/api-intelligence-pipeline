import csv
import os
import json
from collections import Counter, defaultdict

INPUT_CSV = "output/research.csv"
OUTPUT_JSON = "output/pattern_analysis.json"


def load_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [row for row in reader]


def analyze(rows):
    successful = [r for r in rows if r.get("status") == "success"]

    category_counts = Counter(r.get("category", "Unknown") for r in successful)
    auth_counts = Counter(r.get("auth_method", "Unknown") for r in successful)
    self_serve_counts = Counter(r.get("self_serve_or_gated", "Unknown") for r in successful)
    api_type_counts = Counter(r.get("api_type", "Unknown") for r in successful)
    mcp_counts = Counter(r.get("mcp_support", "Unknown") for r in successful)
    buildability_counts = Counter(r.get("buildability", "Unknown") for r in successful)
    blocker_counts = Counter(
        r.get("main_blocker", "None") for r in successful if r.get("main_blocker", "None") not in ("None", "")
    )
    composio_counts = Counter(r.get("composio_toolkit_exists", "Unknown") for r in successful)

    # category -> self-serve vs gated split, to find "which categories are gated"
    category_gating = defaultdict(lambda: Counter())
    for r in successful:
        category_gating[r.get("category", "Unknown")][r.get("self_serve_or_gated", "Unknown")] += 1

    gated_categories = sorted(
        [(cat, counts) for cat, counts in category_gating.items() if counts.get("Gated", 0) > counts.get("Self-serve", 0)],
        key=lambda x: -x[1].get("Gated", 0)
    )
    self_serve_categories = sorted(
        [(cat, counts) for cat, counts in category_gating.items() if counts.get("Self-serve", 0) >= counts.get("Gated", 0)],
        key=lambda x: -x[1].get("Self-serve", 0)
    )

    easy_wins = [r["app_name"] for r in successful
                 if r.get("buildability") == "High" and r.get("self_serve_or_gated") == "Self-serve"]
    needs_outreach = [r["app_name"] for r in successful
                      if r.get("self_serve_or_gated") == "Gated" or r.get("buildability") == "Low"]

    total = len(rows)
    success_total = len(successful)
    failed_total = total - success_total

    insights = []
    if auth_counts:
        top_auth, top_auth_n = auth_counts.most_common(1)[0]
        insights.append(
            f"{top_auth} dominates authentication, used by {top_auth_n} of {success_total} "
            f"successfully-researched apps ({round(top_auth_n/success_total*100) if success_total else 0}%)."
        )
    if self_serve_counts:
        ss = self_serve_counts.get("Self-serve", 0)
        gt = self_serve_counts.get("Gated", 0)
        insights.append(
            f"{ss} apps ({round(ss/success_total*100) if success_total else 0}%) offer self-serve API access; "
            f"{gt} ({round(gt/success_total*100) if success_total else 0}%) are gated behind approval, "
            f"paid plans, or partnership."
        )
    if blocker_counts:
        top_blocker, top_blocker_n = blocker_counts.most_common(1)[0]
        insights.append(f"The most common blocker is '{top_blocker}', affecting {top_blocker_n} apps.")
    if easy_wins:
        insights.append(
            f"{len(easy_wins)} apps are both self-serve and rated High buildability — "
            f"these are the easy wins that could become agent toolkits with no outreach needed."
        )
    if needs_outreach:
        insights.append(
            f"{len(needs_outreach)} apps are gated or low-buildability and would need manual "
            f"outreach, a paid plan, or partnership before a toolkit could be built."
        )
    if mcp_counts.get("Yes", 0):
        insights.append(f"{mcp_counts.get('Yes', 0)} apps already have some form of known MCP support.")
    if composio_counts.get("Yes", 0):
        insights.append(
            f"{composio_counts.get('Yes', 0)} of the 100 apps already have a Composio toolkit; "
            f"the remainder are genuinely new research surface."
        )

    analysis = {
        "total_apps": total,
        "successful_apps": success_total,
        "failed_apps": failed_total,
        "success_rate": round(success_total / total, 4) if total else 0,
        "category_distribution": dict(category_counts.most_common()),
        "auth_method_distribution": dict(auth_counts.most_common()),
        "self_serve_vs_gated": dict(self_serve_counts.most_common()),
        "api_type_distribution": dict(api_type_counts.most_common()),
        "mcp_support_distribution": dict(mcp_counts.most_common()),
        "buildability_distribution": dict(buildability_counts.most_common()),
        "top_blockers": dict(blocker_counts.most_common(10)),
        "composio_toolkit_distribution": dict(composio_counts.most_common()),
        "gated_categories": [c for c, _ in gated_categories],
        "self_serve_categories": [c for c, _ in self_serve_categories],
        "easy_wins": easy_wins,
        "needs_outreach": needs_outreach,
        "insights": insights,
    }
    return analysis


def main():
    if not os.path.exists(INPUT_CSV):
        print(f"Input file not found: {INPUT_CSV}")
        return

    rows = load_rows(INPUT_CSV)
    analysis = analyze(rows)

    os.makedirs(os.path.dirname(OUTPUT_JSON), exist_ok=True)
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(analysis, f, indent=2)

    print(f"Analysis written to {OUTPUT_JSON}")
    print("\nHeadline insights:")
    for line in analysis["insights"]:
        print(f"  - {line}")
    return analysis


if __name__ == "__main__":
    main()
