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
    "report": {"source": "report/report.html", "chart": 430, "shortchart": 360},
    "slides": {"source": "slides/slides.html", "chart": 620, "shortchart": 380},
}


def _chrome():
    for candidate in CHROME:
        if os.path.exists(candidate):
            return candidate
    return shutil.which("google-chrome") or shutil.which("chromium")


def _substitutions():
    with io.open(os.path.join(RESULTS, "results.json"), encoding="utf-8") as source:
        results = json.load(source)
    problems = results["problems"]
    return {
        "count": str(len(problems)),
        "sha": results["dataset"]["sha256"],
        "weak": str(sum(1 for problem in problems if problem["mutation_score"] < 1.0)),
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
