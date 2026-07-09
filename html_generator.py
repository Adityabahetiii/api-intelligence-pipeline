import csv
import json
import os
import html as html_lib

RESEARCH_CSV = "output/research.csv"
PATTERN_JSON = "output/pattern_analysis.json"
VERIFICATION_JSON = "output/verification_report.json"
ACCURACY_COMPARISON_JSON = "output/accuracy_comparison.json"
OUTPUT_HTML = "output/report.html"

ACCURACY_PASS_FILES = sorted(
    [f for f in os.listdir("output")] if os.path.isdir("output") else [],
)


def esc(value):
    return html_lib.escape(str(value)) if value is not None else ""


def load_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [row for row in reader]


def load_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_all_accuracy_passes():
    passes = {}
    if not os.path.isdir("output"):
        return passes
    for fname in os.listdir("output"):
        if fname.startswith("accuracy_report_") and fname.endswith(".json"):
            pass_name = fname[len("accuracy_report_"):-len(".json")]
            with open(os.path.join("output", fname), encoding="utf-8") as f:
                passes[pass_name] = json.load(f)
    return passes


def render_bar_chart(title, data, color="#6366f1", max_items=12):
    if not data:
        return f'<div class="chart-block"><h3>{esc(title)}</h3><p class="muted">No data</p></div>'
    items = list(data.items())[:max_items]
    max_val = max(v for _, v in items) if items else 1
    rows_html = ""
    for label, value in items:
        pct = (value / max_val) * 100 if max_val else 0
        rows_html += f"""
        <div class="bar-row">
          <div class="bar-label" title="{esc(label)}">{esc(label)}</div>
          <div class="bar-track">
            <div class="bar-fill" style="width:{pct:.1f}%; background:{color};"></div>
          </div>
          <div class="bar-value">{esc(value)}</div>
        </div>
        """
    return f'<div class="chart-block"><h3>{esc(title)}</h3>{rows_html}</div>'


def render_table(rows):
    if not rows:
        return "<p class='muted'>No successful results yet.</p>"
    headers = [
        ("app_name", "App"),
        ("category", "Category"),
        ("one_line_description", "Description"),
        ("auth_method", "Auth"),
        ("self_serve_or_gated", "Access"),
        ("api_type", "API Type"),
        ("mcp_support", "MCP"),
        ("buildability", "Buildability"),
        ("main_blocker", "Main Blocker"),
        ("composio_toolkit_exists", "In Composio?"),
        ("evidence_url", "Evidence"),
    ]
    thead = "".join(f"<th>{esc(label)}</th>" for _, label in headers)
    tbody = ""
    for row in rows:
        cells = ""
        for key, _ in headers:
            val = row.get(key, "")
            if key == "evidence_url" and val:
                cells += f'<td><a href="{esc(val)}" target="_blank" rel="noopener">source</a></td>'
            elif key == "buildability":
                cls = {"High": "pill-high", "Medium": "pill-medium", "Low": "pill-low"}.get(val, "")
                cells += f'<td><span class="pill {cls}">{esc(val)}</span></td>'
            elif key == "self_serve_or_gated":
                cls = "pill-high" if val == "Self-serve" else "pill-low"
                cells += f'<td><span class="pill {cls}">{esc(val)}</span></td>'
            else:
                cells += f"<td>{esc(val)}</td>"
        tbody += f"<tr>{cells}</tr>"
    return f'<div class="table-wrapper"><table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table></div>'


def render_verification_rows(pass_data, limit=None):
    rows = pass_data.get("rows", [])
    if limit:
        rows = rows[:limit]
    out = ""
    for row in rows:
        field_cells = ""
        miss_count = 0
        for field, detail in row["fields"].items():
            hit = detail["hit"]
            if not hit:
                miss_count += 1
            icon = "✓" if hit else "✗"
            cls = "hit" if hit else "miss"
            detail_span = ""
            if not hit:
                agent_val = esc(detail["agent"])
                truth_val = esc(detail["ground_truth"])
                detail_span = f'<span class="v-detail">agent: {agent_val} &rarr; truth: {truth_val}</span>'
            field_cells += (
                f'<div class="v-field {cls}"><span class="v-icon">{icon}</span>'
                f'<span class="v-fieldname">{esc(field)}</span>'
                f'{detail_span}'
                f'</div>'
            )
        status_icon = " ⚠️" if miss_count else " ✅"
        out += f'<div class="v-row"><div class="v-app">{esc(row["app_name"])}{status_icon}</div><div class="v-fields">{field_cells}</div></div>'
    return out


def render_insights(insights):
    if not insights:
        return "<p class='muted'>Run pattern_analyzer.py to generate insights.</p>"
    return "".join(f'<li>{esc(line)}</li>' for line in insights)


def render_needs_human(rows):
    flagged = [r for r in rows if r.get("needs_human") == "Yes"]
    if not flagged:
        return "<p class='muted'>No apps were flagged for human review in this run.</p>"
    items = ""
    for r in flagged:
        items += f'<li><strong>{esc(r.get("app_name"))}</strong> — {esc(r.get("error", "unspecified"))}</li>'
    return f"<ul class='human-list'>{items}</ul>"


CSS = """
:root {
  --bg: #0b0e14;
  --panel: #12161f;
  --panel-2: #171c28;
  --border: #232938;
  --text: #e6e9f0;
  --muted: #8892a6;
  --accent: #6366f1;
  --good: #22c55e;
  --warn: #f59e0b;
  --bad: #ef4444;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, Helvetica, Arial, sans-serif;
  line-height: 1.5;
}
.wrap { max-width: 1180px; margin: 0 auto; padding: 40px 28px 100px; }
header.hero {
  padding: 56px 28px 40px;
  background: radial-gradient(circle at top left, #1b1f33, var(--bg) 60%);
  border-bottom: 1px solid var(--border);
}
header.hero .wrap { padding-top: 0; padding-bottom: 0; }
header.hero h1 { font-size: 30px; margin: 0 0 10px; letter-spacing: -0.01em; }
header.hero p.sub { color: var(--muted); font-size: 16px; margin: 0 0 24px; max-width: 720px; }
.stat-strip { display: flex; flex-wrap: wrap; gap: 14px; }
.stat {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 18px;
  min-width: 130px;
}
.stat .num { font-size: 24px; font-weight: 700; color: var(--accent); }
.stat .lbl { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; margin-top: 2px; }

section { margin: 48px 0; }
section h2 {
  font-size: 20px;
  margin: 0 0 6px;
  display: flex; align-items: center; gap: 10px;
}
section h2 .tag {
  font-size: 11px; text-transform: uppercase; letter-spacing: .06em;
  background: var(--panel-2); border: 1px solid var(--border); color: var(--muted);
  padding: 3px 8px; border-radius: 999px;
}
section > p.desc { color: var(--muted); margin: 0 0 20px; max-width: 780px; font-size: 14px; }

.insights-box {
  background: linear-gradient(135deg, #1a1f35, #12161f);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 24px 26px;
}
.insights-box ul { margin: 0; padding-left: 20px; }
.insights-box li { margin: 8px 0; font-size: 15px; }

.charts-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; }
.chart-block { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; }
.chart-block h3 { margin: 0 0 12px; font-size: 14px; color: var(--muted); font-weight: 600; text-transform: uppercase; letter-spacing: .03em;}
.bar-row { display: flex; align-items: center; gap: 8px; margin-bottom: 7px; font-size: 12.5px; }
.bar-label { width: 130px; flex-shrink: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text); }
.bar-track { flex-grow: 1; background: var(--panel-2); border-radius: 4px; height: 12px; overflow: hidden; }
.bar-fill { height: 100%; border-radius: 4px; }
.bar-value { width: 28px; text-align: right; flex-shrink: 0; color: var(--muted); }

.pipeline-steps { display: flex; flex-wrap: wrap; gap: 12px; }
.pstep {
  flex: 1; min-width: 160px;
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px 18px;
}
.pstep .n { color: var(--accent); font-weight: 700; font-size: 13px; }
.pstep h4 { margin: 6px 0 4px; font-size: 14px; }
.pstep p { margin: 0; font-size: 12.5px; color: var(--muted); }

.human-list { padding-left: 18px; font-size: 13.5px; color: var(--text); }
.human-list li { margin: 6px 0; }
.human-list strong { color: var(--warn); }

table { width: 100%; border-collapse: collapse; font-size: 12.5px; background: var(--panel); }
.table-wrapper { border: 1px solid var(--border); border-radius: 12px; overflow: auto; max-height: 640px; }
th, td { text-align: left; padding: 9px 12px; border-bottom: 1px solid var(--border); white-space: nowrap; }
td { white-space: normal; max-width: 260px; }
th { background: var(--panel-2); position: sticky; top: 0; color: var(--muted); font-weight: 600; text-transform: uppercase; font-size: 11px; letter-spacing: .03em; }
tr:hover td { background: #171c2a; }
a { color: var(--accent); }

.pill { padding: 2px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.pill-high { background: rgba(34,197,94,.15); color: var(--good); }
.pill-medium { background: rgba(245,158,11,.15); color: var(--warn); }
.pill-low { background: rgba(239,68,68,.15); color: var(--bad); }

.accuracy-summary { display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 20px; }
.accuracy-card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 18px 22px; min-width: 160px; }
.accuracy-card .big { font-size: 28px; font-weight: 700; }
.accuracy-card .big.good { color: var(--good); }
.accuracy-card .big.mid { color: var(--warn); }
.accuracy-card .small { color: var(--muted); font-size: 12px; margin-top: 4px; }

.v-row { border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; margin-bottom: 10px; background: var(--panel); }
.v-app { font-weight: 600; margin-bottom: 8px; }
.v-fields { display: flex; flex-wrap: wrap; gap: 8px; }
.v-field { font-size: 11.5px; padding: 4px 9px; border-radius: 999px; display: flex; gap: 6px; align-items: center; background: var(--panel-2); }
.v-field.hit { color: var(--good); }
.v-field.miss { color: var(--bad); flex-direction: column; align-items: flex-start; border-radius: 8px; }
.v-detail { color: var(--muted); font-size: 10.5px; }
.v-icon { font-weight: 700; }

.muted { color: var(--muted); }
footer { text-align: center; padding: 40px 0 10px; color: var(--muted); font-size: 12px; }
"""


def generate_html(rows, analysis, verification, accuracy_passes, accuracy_comparison):
    successful_rows = [r for r in rows if r.get("status") == "success"]
    total = analysis.get("total_apps", len(rows))
    success_total = analysis.get("successful_apps", len(successful_rows))
    success_rate = round(analysis.get("success_rate", 0) * 100, 1)

    stat_strip = f"""
    <div class="stat"><div class="num">{total}</div><div class="lbl">Apps researched</div></div>
    <div class="stat"><div class="num">{success_total}</div><div class="lbl">Successfully extracted</div></div>
    <div class="stat"><div class="num">{success_rate}%</div><div class="lbl">Pipeline success rate</div></div>
    <div class="stat"><div class="num">{verification.get('valid_apps', 'N/A')}</div><div class="lbl">Schema-valid rows</div></div>
    """
    if accuracy_comparison:
        stat_strip += f"""
        <div class="stat"><div class="num">{round(accuracy_comparison.get('overall_accuracy_b', 0) * 100, 1)}%</div><div class="lbl">Verified accuracy (final pass)</div></div>
        """

    insights_html = render_insights(analysis.get("insights", []))

    charts_html = "".join([
        render_bar_chart("Category distribution", analysis.get("category_distribution", {}), "#6366f1"),
        render_bar_chart("Auth method distribution", analysis.get("auth_method_distribution", {}), "#22c55e"),
        render_bar_chart("Self-serve vs gated", analysis.get("self_serve_vs_gated", {}), "#f59e0b"),
        render_bar_chart("API type distribution", analysis.get("api_type_distribution", {}), "#06b6d4"),
        render_bar_chart("MCP support", analysis.get("mcp_support_distribution", {}), "#ec4899"),
        render_bar_chart("Buildability", analysis.get("buildability_distribution", {}), "#a855f7"),
        render_bar_chart("Top blockers", analysis.get("top_blockers", {}), "#ef4444"),
        render_bar_chart("Already in Composio?", analysis.get("composio_toolkit_distribution", {}), "#14b8a6"),
    ])

    pipeline_html = """
    <p class="methodology" style="color:var(--muted); margin-bottom: 24px;"><strong>Methodology:</strong> Official developer documentation was collected using Tavily, documentation was scraped with Firecrawl, structured fields were extracted using the configured LLM, and results were validated using schema validation and manual verification.</p>
    <div class="pipeline-steps">
      <div class="pstep"><div class="n">01</div><h4>Discover docs</h4><p>Tavily discovers official documentation.</p></div>
      <div class="pstep"><div class="n">02</div><h4>Scrape</h4><p>Firecrawl scrapes documentation.</p></div>
      <div class="pstep"><div class="n">03</div><h4>Check Composio</h4><p>Composio SDK checks toolkit availability.</p></div>
      <div class="pstep"><div class="n">04</div><h4>Extract</h4><p>Groq/OpenAI-compatible LLM extracts structured JSON, with automatic regex-based sleep for rate limits and exponential backoff.</p></div>
      <div class="pstep"><div class="n">05</div><h4>Verify</h4><p>Verifier validates schema.</p></div>
      <div class="pstep"><div class="n">06</div><h4>Accuracy</h4><p>Accuracy checker performs manual verification.</p></div>
      <div class="pstep"><div class="n">07</div><h4>Analyze</h4><p>Pattern analyzer generates statistics.</p></div>
      <div class="pstep"><div class="n">08</div><h4>Report</h4><p>HTML generator builds the final report.</p></div>
    </div>
    """

    human_needed_html = render_needs_human(rows)

    accuracy_html = ""
    if accuracy_passes:
        pass_names = sorted(accuracy_passes.keys())
        cards = ""
        for name in pass_names:
            acc = accuracy_passes[name].get("overall_accuracy", 0) * 100
            cls = "good" if acc >= 85 else "mid"
            cards += f"""
            <div class="accuracy-card">
              <div class="big {cls}">{acc:.1f}%</div>
              <div class="small">{esc(name)} · {accuracy_passes[name].get('sample_size', 0)} apps sampled</div>
            </div>
            """
        if accuracy_comparison:
            cards += f"""
            <div class="accuracy-card">
              <div class="big good">{accuracy_comparison.get('improvement', 0) * 100:+.1f} pts</div>
              <div class="small">{esc(accuracy_comparison.get('pass_a'))} &rarr; {esc(accuracy_comparison.get('pass_b'))}</div>
            </div>
            """
        latest_pass = accuracy_passes[pass_names[-1]]
        rows_html = render_verification_rows(latest_pass, limit=25)
        accuracy_html = f"""
        <div class="accuracy-summary">{cards}</div>
        <h3 style="font-size:14px;color:var(--muted);text-transform:uppercase;letter-spacing:.03em;margin:24px 0 12px;">
          Hits and misses — {esc(pass_names[-1])} sample
        </h3>
        {rows_html}
        """
    else:
        accuracy_html = """
        <p class="muted">
          No accuracy pass has been scored yet. Run:
          <code>python accuracy_checker.py sample --n 15</code>,
          fill in <code>output/accuracy_review.csv</code> by hand against the real docs,
          then <code>python accuracy_checker.py score --pass-name pass1</code>.
        </p>
        """

    table_html = render_table(successful_rows)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Composio App Research — Case Study</title>
<style>{CSS}</style>
</head>
<body>

<header class="hero">
  <div class="wrap">
    <h1>Researching 100 apps for agent-toolkit readiness</h1>
    <p class="sub">
      An automated pipeline (apps.csv → Tavily → Firecrawl → LLM Extraction (Groq/OpenAI-compatible) → research.csv → verifier.py → accuracy_checker.py → pattern_analyzer.py → report.html) researched auth,
      access model, API surface, and buildability for 100 apps across 10 categories — then a human
      verification loop checked the agent's answers against the real docs.
    </p>
    <div class="stat-strip">
      {stat_strip}
    </div>
  </div>
</header>

<div class="wrap">

  <section>
    <h2>Patterns <span class="tag">headline</span></h2>
    <p class="desc">What the 100 rows actually say, before you read a single one of them.</p>
    <div class="insights-box"><ul>{insights_html}</ul></div>
  </section>

  <section>
    <h2>Distributions</h2>
    <p class="desc">Where the data clusters across auth, access model, API shape, and blockers.</p>
    <div class="charts-grid">{charts_html}</div>
  </section>

  <section>
    <h2>The agent <span class="tag">how it was built</span></h2>
    <p class="desc">A script-based pipeline, not a manual spreadsheet. Each app flows through eight stages, continuing past individual failures instead of stopping.</p>
    {pipeline_html}
    <h3 style="font-size:14px;color:var(--muted);text-transform:uppercase;letter-spacing:.03em;margin:24px 0 12px;">Where a human was needed</h3>
    {human_needed_html}
  </section>

  <section>
    <h2>Verification <span class="tag">accuracy</span></h2>
    <p class="desc">A sample of the 100 was cross-checked by hand against the real documentation. Accuracy shown honestly, including misses, with before/after if a correction pass was run.</p>
    {accuracy_html}
  </section>

  <section>
    <h2>Full results</h2>
    <p class="desc">All {len(successful_rows)} successfully researched apps, with evidence links.</p>
    {table_html}
  </section>

</div>

<footer>Generated by main.py → verifier.py → accuracy_checker.py → pattern_analyzer.py → html_generator.py</footer>

</body>
</html>
"""


def main():
    rows = load_rows(RESEARCH_CSV)
    analysis = load_json(PATTERN_JSON)
    verification = load_json(VERIFICATION_JSON)
    accuracy_passes = load_all_accuracy_passes()
    accuracy_comparison = load_json(ACCURACY_COMPARISON_JSON)

    if not rows:
        print(f"Warning: {RESEARCH_CSV} is empty or missing. Run main.py first.")
    if not analysis:
        print(f"Warning: {PATTERN_JSON} is empty or missing. Run pattern_analyzer.py first.")

    html_out = generate_html(rows, analysis, verification, accuracy_passes, accuracy_comparison)

    os.makedirs(os.path.dirname(OUTPUT_HTML), exist_ok=True)
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(html_out)

    print(f"Report written to {OUTPUT_HTML}")


if __name__ == "__main__":
    main()
