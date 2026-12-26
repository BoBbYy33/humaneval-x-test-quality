"""Builds the report and the slide deck as PDFs from the current results.

Both documents are plain HTML with the charts substituted in from results/, so neither can drift
away from the data it describes. Headless Chrome prints them. Run after ./run.sh:

    python3 build_docs.py            both
    python3 build_docs.py report     only the report
    python3 build_docs.py slides     only the slides
"""

import io
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(ROOT, "results")

CHROME = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "/Applications/Chromium.app/Contents/MacOS/Chromium",
          "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser")

# Each document, and how wide its charts should be drawn
DOCUMENTS = {
    "report": {"source": "report/report.html", "chart": 420, "shortchart": 330},
    "slides": {"source": "slides/slides.html", "chart": 620, "shortchart": 380},
}


def _chrome():
    for candidate in CHROME:
        if os.path.exists(candidate):
            return candidate
    return shutil.which("google-chrome") or shutil.which("chromium")


def _trials():
    """How many inputs the distinguishing search tries, read from the tool itself."""
    sys.path.insert(0, os.path.join(ROOT, "tool"))
    try:
        import distinguish
        return str(distinguish.TRIALS)
    except Exception:
        return "600"


def _substitutions():
    """Every figure the documents quote, computed from the results.

    The prose cites these by name rather than spelling numbers out, so re-running the tool over a
    different set of problems can never leave a stale figure in the report or on a slide.
    """
    import collections

    with io.open(os.path.join(RESULTS, "results.json"), encoding="utf-8") as source:
        results = json.load(source)
    problems = results["problems"]

    branching = [p for p in problems if p["branches_total"] > 0]
    full_coverage = [p for p in branching if p["branch_coverage"] == 1.0]
    missing_a_mutant = [p for p in full_coverage if p["mutation_score"] < 1.0]
    survivors = collections.Counter(
        mutant.get("mutator", "").split(".")[-1]
        for problem in problems for mutant in problem["surviving_mutants"])
    missing = collections.Counter(
        category for problem in problems for category in problem["categories_missing"])

    def mean(values):
        values = list(values)
        return sum(values) / len(values) if values else 0.0

    def group(*names):
        return sum(count for name, count in survivors.items()
                   if any(name.startswith(prefix) for prefix in names))

    total_survivors = sum(survivors.values())
    boundary = group("ConditionalsBoundary")

    return {
        "count": str(len(problems)),
        "trials": _trials(),
        "sha": results["dataset"]["sha256"],
        "weak": str(sum(1 for p in problems if p["mutation_score"] < 1.0)),
        "mean_mutation": "%.1f%%" % (100 * mean(p["mutation_score"] for p in problems)),
        "mean_branch": "%.1f%%" % (100 * mean(p["branch_coverage"] for p in branching)),
        "branching": str(len(branching)),
        "branchless": str(len(problems) - len(branching)),
        "full_coverage": str(len(full_coverage)),
        "full_coverage_missing": str(len(missing_a_mutant)),
        "survivors": str(total_survivors),
        "survivors_boundary": str(boundary),
        "survivors_boundary_share": "%.0f%%" % (100 * boundary / total_survivors)
                                    if total_survivors else "0%",
        "survivors_remove": str(group("RemoveConditional")),
        "survivors_math": str(group("Math")),
        "survivors_return": str(group("PrimitiveReturns", "EmptyObjectReturnVals",
                                      "BooleanTrueReturn", "BooleanFalseReturn",
                                      "NullReturnVals")),
        "wrong_built": str(sum(p["wrong_programs_built"] for p in problems)),
        "wrong_accepted": str(sum(p["wrong_programs_accepted"] for p in problems)),
        "wrong_proven": str(sum(p.get("wrong_programs_proven", 0) for p in problems)),
        "wrong_equivalent": str(sum(p["wrong_programs_accepted"] - p.get("wrong_programs_proven", 0)
                                    for p in problems)),
        "problems_with_proven": str(sum(1 for p in problems if p.get("wrong_programs_proven", 0))),
        "missing_invalid": str(missing["invalid"]),
        "missing_negative": str(missing["negative"]),
        "missing_boundary": str(missing["boundary"]),
        "missing_empty": str(missing["empty"]),
        "suites_passing": str(sum(1 for p in problems if p["suite_passes"])),
        "lowest_mutation": "%.0f%%" % (100 * min(p["mutation_score"] for p in problems)),
    }


def _inline(name, width):
    """Puts a chart's SVG into the document, scaled to a width the page can hold.

    The height follows from the viewBox, so the chart keeps its proportions, and inlining means
    the PDF needs no other file beside it.
    """
    path = os.path.join(RESULTS, name)
    if not os.path.exists(path):
        raise SystemExit(f"missing chart {path} - run ./run.sh first")
    with io.open(path, encoding="utf-8") as source:
        svg = source.read()
    box = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    if box:
        ratio = float(box.group(2)) / float(box.group(1))
        svg = re.sub(r'width="[\d.]+" height="[\d.]+"',
                     'width="%d" height="%d"' % (width, round(width * ratio)), svg, count=1)
    return '<div class="chart">%s</div>' % svg


def build(which):
    document = DOCUMENTS[which]
    source_path = os.path.join(ROOT, document["source"])
    with io.open(source_path, encoding="utf-8") as source:
        html = source.read()

    for name, value in _substitutions().items():
        html = html.replace("{{%s}}" % name, value)
    html = re.sub(r"\{\{chart:([^}]+)\}\}",
                  lambda m: _inline(m.group(1), document["chart"]), html)
    html = re.sub(r"\{\{shortchart:([^}]+)\}\}",
                  lambda m: _inline(m.group(1), document["shortchart"]), html)

    left = re.findall(r"\{\{[^}]+\}\}", html)
    if left:
        raise SystemExit(f"unsubstituted placeholders remain in {which}: {sorted(set(left))}")

    built = source_path.replace(".html", ".built.html")
    with io.open(built, "w", encoding="utf-8") as target:
        target.write(html)

    browser = _chrome()
    if browser is None:
        print(f"Chrome or Chromium was not found, so only the HTML was built: {built}")
        print("Open it and print to PDF, or install Chrome and run this again.")
        return 1

    pdf = os.path.join(os.path.dirname(source_path), which + ".pdf")
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-sandbox",
                    "--no-pdf-header-footer", f"--print-to-pdf={pdf}", "file://" + built],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    with io.open(pdf, "rb") as source:
        pages = re.findall(rb"/Count\s+(\d+)", source.read())
    print("built %s (%d pages, %.0f KB)"
          % (pdf, int(pages[0]) if pages else 0, os.path.getsize(pdf) / 1024))
    return 0


if __name__ == "__main__":
    wanted = sys.argv[1:] or list(DOCUMENTS)
    for name in wanted:
        if name not in DOCUMENTS:
            raise SystemExit(f"unknown document {name}; choose from {', '.join(DOCUMENTS)}")
    sys.exit(max(build(name) for name in wanted))
