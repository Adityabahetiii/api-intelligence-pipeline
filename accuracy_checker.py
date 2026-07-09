"""
Verification loop for the research pipeline.

This is the "accuracy" half of the assignment: the raw research.csv is the
agent's first pass. This script:

  1. `sample`  - pulls a random sample of N apps from research.csv and writes
                 output/accuracy_review.csv with the agent's answers next to
                 BLANK "human_*" columns for you to fill in by hand while
                 reading the real docs at each evidence_url.

  2. `score`   - once you've filled in the human_* columns, compares the
                 agent's fields against your ground truth field-by-field,
                 and writes a JSON report with per-field and overall
                 accuracy, plus every hit/miss listed explicitly.

  3. `compare` - once you've done this twice (e.g. once right after the
                 first pipeline run, and again after fixing a prompt bug or
                 re-scraping failed apps), compares two score reports to
                 show accuracy moving from pass 1 to pass 2. This is the
                 "how accuracy improved because of the verification loop"
                 evidence the assignment asks for.

Usage:
    python accuracy_checker.py sample --n 15
    ... manually fill in output/accuracy_review.csv using real docs ...
    python accuracy_checker.py score --pass-name pass1
    ... make fixes to research_agent.py / research.csv / re-run failed apps ...
    python accuracy_checker.py sample --n 15 --same-as-pass pass1   (re-checks the same apps)
    ... fill in output/accuracy_review.csv again ...
    python accuracy_checker.py score --pass-name pass2
    python accuracy_checker.py compare --pass-a pass1 --pass-b pass2
"""
import csv
import os
import json
import random
import argparse

RESEARCH_CSV = "output/research.csv"
REVIEW_CSV = "output/accuracy_review.csv"
REPORT_DIR = "output"

CHECK_FIELDS = [
    "category",
    "one_line_description",
    "auth_method",
    "self_serve_or_gated",
    "api_type",
    "api_scope",
    "mcp_support",
    "buildability",
    "main_blocker",
]


def _load_rows():
    if not os.path.exists(RESEARCH_CSV):
        raise SystemExit(f"{RESEARCH_CSV} not found. Run main.py first.")
    with open(RESEARCH_CSV, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("status") == "success"]


def cmd_sample(args):
    rows = _load_rows()
    if not rows:
        raise SystemExit("No successful rows in research.csv to sample from.")

    if args.same_as_pass:
        prior_path = os.path.join(REPORT_DIR, f"accuracy_report_{args.same_as_pass}.json")
        if not os.path.exists(prior_path):
            raise SystemExit(f"Could not find {prior_path} to re-use its app list.")
        with open(prior_path, encoding="utf-8") as f:
            prior = json.load(f)
        app_names = {r["app_name"] for r in prior["rows"]}
        sample = [r for r in rows if r["app_name"] in app_names]
    else:
        n = min(args.n, len(rows))
        random.seed(42)  # reproducible sampling
        sample = random.sample(rows, n)

    fieldnames = ["app_name", "evidence_url"]
    for field in CHECK_FIELDS:
        fieldnames.append(f"agent_{field}")
        fieldnames.append(f"human_{field}")
    fieldnames.append("human_notes")

    with open(REVIEW_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in sample:
            out = {"app_name": row["app_name"], "evidence_url": row.get("evidence_url", "")}
            for field in CHECK_FIELDS:
                out[f"agent_{field}"] = row.get(field, "")
                out[f"human_{field}"] = ""  # <-- fill this in by hand after checking evidence_url
            out["human_notes"] = ""
            writer.writerow(out)

    print(f"Wrote {len(sample)} apps to {REVIEW_CSV}")
    print("Open each evidence_url, compare against agent_<field> columns,")
    print("and fill in human_<field> with what the docs actually say.")
    print("Leave human_<field> blank ONLY if you agree with the agent's answer verbatim.")


def _normalize(value):
    return (value or "").strip().lower()


def cmd_score(args):
    if not os.path.exists(REVIEW_CSV):
        raise SystemExit(f"{REVIEW_CSV} not found. Run 'sample' first and fill it in.")

    with open(REVIEW_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    field_hits = {field: 0 for field in CHECK_FIELDS}
    field_total = {field: 0 for field in CHECK_FIELDS}
    row_results = []

    for row in rows:
        row_detail = {"app_name": row["app_name"], "fields": {}}
        for field in CHECK_FIELDS:
            agent_val = row.get(f"agent_{field}", "")
            human_val = row.get(f"human_{field}", "")
            # blank human field = reviewer agreed with the agent
            ground_truth = human_val if human_val.strip() else agent_val
            is_hit = _normalize(agent_val) == _normalize(ground_truth)
            field_total[field] += 1
            if is_hit:
                field_hits[field] += 1
            row_detail["fields"][field] = {
                "agent": agent_val,
                "ground_truth": ground_truth,
                "hit": is_hit,
            }
        row_results.append(row_detail)

    per_field_accuracy = {
        field: round(field_hits[field] / field_total[field], 4) if field_total[field] else 0
        for field in CHECK_FIELDS
    }
    total_hits = sum(field_hits.values())
    total_checks = sum(field_total.values())
    overall_accuracy = round(total_hits / total_checks, 4) if total_checks else 0

    report = {
        "pass_name": args.pass_name,
        "sample_size": len(rows),
        "overall_accuracy": overall_accuracy,
        "per_field_accuracy": per_field_accuracy,
        "rows": row_results,
    }

    out_path = os.path.join(REPORT_DIR, f"accuracy_report_{args.pass_name}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"[{args.pass_name}] Overall accuracy: {overall_accuracy * 100:.1f}% "
          f"({total_hits}/{total_checks} field checks)")
    for field, acc in per_field_accuracy.items():
        print(f"  {field}: {acc * 100:.1f}%")
    print(f"Report written to {out_path}")


def cmd_compare(args):
    path_a = os.path.join(REPORT_DIR, f"accuracy_report_{args.pass_a}.json")
    path_b = os.path.join(REPORT_DIR, f"accuracy_report_{args.pass_b}.json")
    for p in (path_a, path_b):
        if not os.path.exists(p):
            raise SystemExit(f"{p} not found. Run 'score' for that pass first.")

    with open(path_a, encoding="utf-8") as f:
        a = json.load(f)
    with open(path_b, encoding="utf-8") as f:
        b = json.load(f)

    comparison = {
        "pass_a": args.pass_a,
        "pass_b": args.pass_b,
        "overall_accuracy_a": a["overall_accuracy"],
        "overall_accuracy_b": b["overall_accuracy"],
        "improvement": round(b["overall_accuracy"] - a["overall_accuracy"], 4),
        "per_field": {},
    }
    for field in CHECK_FIELDS:
        acc_a = a["per_field_accuracy"].get(field, 0)
        acc_b = b["per_field_accuracy"].get(field, 0)
        comparison["per_field"][field] = {
            "a": acc_a,
            "b": acc_b,
            "delta": round(acc_b - acc_a, 4),
        }

    out_path = os.path.join(REPORT_DIR, "accuracy_comparison.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(comparison, f, indent=2)

    print(f"{args.pass_a}: {a['overall_accuracy']*100:.1f}%  ->  {args.pass_b}: {b['overall_accuracy']*100:.1f}%")
    print(f"Improvement: {comparison['improvement']*100:+.1f} points")
    print(f"Comparison written to {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Accuracy verification loop for research.csv")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sample = sub.add_parser("sample", help="Sample apps for human review")
    p_sample.add_argument("--n", type=int, default=15)
    p_sample.add_argument("--same-as-pass", type=str, default=None,
                           help="Re-sample the same apps used in a prior pass, e.g. pass1")
    p_sample.set_defaults(func=cmd_sample)

    p_score = sub.add_parser("score", help="Score a filled-in accuracy_review.csv")
    p_score.add_argument("--pass-name", type=str, required=True, help="e.g. pass1, pass2")
    p_score.set_defaults(func=cmd_score)

    p_compare = sub.add_parser("compare", help="Compare two scored passes")
    p_compare.add_argument("--pass-a", type=str, required=True)
    p_compare.add_argument("--pass-b", type=str, required=True)
    p_compare.set_defaults(func=cmd_compare)

    args = parser.parse_args()
    os.makedirs(REPORT_DIR, exist_ok=True)
    args.func(args)


if __name__ == "__main__":
    main()
