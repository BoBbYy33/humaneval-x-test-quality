"""The charts of the results, written as plain SVG.

SVG is written by hand on purpose: the tool then needs nothing beyond Python itself, a JDK
and Maven, which is what makes a run reproducible on someone else's machine.

Colours, mark shapes and labelling follow one convention throughout: a light chart surface,
recessive grid lines, bars no thicker than 24px with a 4px rounded data end and a square
baseline, a 2px surface gap between touching bars, and text in a neutral ink rather than in
the colour of the series. The two-series charts use blue and orange, which stay apart for
red-green and blue-yellow colour blindness; the orange sits below 3:1 against white, so every
bar also carries its value as a direct label and never relies on colour alone.
"""

import html

SURFACE = "#ffffff"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e5e5e5"
SERIES_1 = "#257de0"   # blue
SERIES_2 = "#f47230"   # orange

FONT = "system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"
CORNER = 4
GAP = 2
MAX_BAR = 24


def _text(x, y, content, size=11, fill=TEXT_SECONDARY, anchor="start", weight="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">'
            f'{html.escape(str(content))}</text>')


def _bar_right(x, y, width, height, fill):
    """A horizontal bar growing to the right: square at the baseline, rounded at the end."""
    if width <= CORNER:
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(width, 0.6):.1f}" height="{height:.1f}" fill="{fill}"/>'
    right = x + width
    return (f'<path d="M{x:.1f},{y:.1f} H{right - CORNER:.1f} '
            f'Q{right:.1f},{y:.1f} {right:.1f},{y + CORNER:.1f} '
            f'V{y + height - CORNER:.1f} '
            f'Q{right:.1f},{y + height:.1f} {right - CORNER:.1f},{y + height:.1f} '
            f'H{x:.1f} Z" fill="{fill}"/>')


def _bar_up(x, baseline, width, height, fill):
    """A vertical bar growing upwards: square at the baseline, rounded at the top."""
    if height <= CORNER:
        return f'<rect x="{x:.1f}" y="{baseline - max(height, 0.6):.1f}" width="{width:.1f}" height="{max(height, 0.6):.1f}" fill="{fill}"/>'
    top = baseline - height
    return (f'<path d="M{x:.1f},{baseline:.1f} V{top + CORNER:.1f} '
            f'Q{x:.1f},{top:.1f} {x + CORNER:.1f},{top:.1f} '
            f'H{x + width - CORNER:.1f} '
            f'Q{x + width:.1f},{top:.1f} {x + width:.1f},{top + CORNER:.1f} '
            f'V{baseline:.1f} Z" fill="{fill}"/>')


def _tick_step(tallest):
    """A step that leaves at most six gridlines, on a round number."""
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000):
        if tallest / step <= 6:
            return step
    return max(1, tallest // 6)


def _legend(x, y, entries):
    parts = []
    offset = x
    for colour, label in entries:
        parts.append(f'<rect x="{offset:.1f}" y="{y - 7:.1f}" width="9" height="9" rx="2" fill="{colour}"/>')
        parts.append(_text(offset + 14, y, label, size=11, fill=TEXT_SECONDARY))
        offset += 16 + 7.0 * len(label)
    return "".join(parts)


def _svg(width, height, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img">'
            f'<title>{html.escape(title)}</title>'
            f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>'
            f'{body}</svg>\n')


def mutation_vs_coverage(records, limit=None, band=None):
    """Mutation score beside branch coverage, one pair of bars per problem.

    Both measures are percentages, so they share a single axis: the gap between the two
    bars of a problem is the point of the chart.

    Only the problems whose suite misses at least one mutant are drawn. The rest would be
    forty identical full-length pairs, which crowds the page without saying anything; the
    full table is in results.csv.
    """
    weak = [record for record in records if record["mutation_score"] < 1.0]
    rows = sorted(weak or records, key=lambda record: record["mutation_score"])
    subtitle = (f"The {len(weak)} of {len(records)} problems whose suite misses at least one mutant"
                if weak else f"All {len(records)} problems")
    if limit is not None and len(rows) > limit:
        # A slide cannot carry thirteen rows legibly, so it shows the worst few instead
        rows = rows[:limit]
        subtitle = f"The {limit} weakest suites of the {len(records)} problems measured"
    left, right, top = 86, 58, 72
    thickness = band or 11
    band = 2 * thickness + GAP + 12
    height = top + band * len(rows) + 44
    width = 760
    plot = width - left - right

    body = [_text(left - 66, 22, "Mutation score against branch coverage", size=13,
                  fill=TEXT_PRIMARY, weight="600"),
            _text(left - 66, 38, subtitle, size=11, fill=TEXT_SECONDARY),
            _legend(left - 66, 56, [(SERIES_1, "Mutation score"), (SERIES_2, "Branch coverage")])]

    for fraction in (0, 0.25, 0.5, 0.75, 1.0):
        x = left + plot * fraction
        body.append(f'<line x1="{x:.1f}" y1="{top - 6:.1f}" x2="{x:.1f}" '
                    f'y2="{top + band * len(rows):.1f}" stroke="{GRID}" stroke-width="1"/>')
        body.append(_text(x, top + band * len(rows) + 18, f"{fraction:.0%}", anchor="middle"))

    for index, record in enumerate(rows):
        y = top + index * band
        body.append(_text(left - 8, y + 15, record["task_id"], anchor="end", fill=TEXT_PRIMARY))
        for number, (key, colour) in enumerate(
                (("mutation_score", SERIES_1), ("branch_coverage", SERIES_2))):
            value = record[key]
            bar_y = y + number * (thickness + GAP)
            body.append(_bar_right(left, bar_y, plot * value, thickness, colour))
            body.append(_text(left + plot * value + 6, bar_y + thickness - 1.5, f"{value:.0%}",
                              size=10, fill=TEXT_SECONDARY))

    return _svg(width, height, "".join(body), "Mutation score against branch coverage per problem")


def mutation_score_distribution(records):
    """How many problems fall in each ten-point band of mutation score."""
    edges = [(low / 10, (low + 1) / 10) for low in range(10)]
    counts = []
    for low, high in edges:
        counts.append(sum(1 for record in records
                          if low <= record["mutation_score"] < high
                          or (high == 1.0 and record["mutation_score"] == 1.0)))

    width, height = 560, 260
    left, bottom, top = 44, 56, 54
    plot_width = width - left - 24
    baseline = height - bottom
    tallest = max(counts) or 1
    slot = plot_width / len(counts)
    bar = min(MAX_BAR, slot - 10)

    body = [_text(left - 30, 24, "How many problems score how well", size=13,
                  fill=TEXT_PRIMARY, weight="600"),
            _text(left - 30, 40, "Mutation score of the benchmark's own test suite",
                  size=11, fill=TEXT_SECONDARY)]

    for step in range(0, tallest + 1, _tick_step(tallest)):
        y = baseline - (baseline - top) * step / tallest
        body.append(f'<line x1="{left:.1f}" y1="{y:.1f}" x2="{width - 24:.1f}" y2="{y:.1f}" '
                    f'stroke="{GRID}" stroke-width="1"/>')
        body.append(_text(left - 8, y + 4, step, anchor="end"))

    for index, ((low, high), count) in enumerate(zip(edges, counts)):
        x = left + index * slot + (slot - bar) / 2
        scaled = (baseline - top) * count / tallest
        body.append(_bar_up(x, baseline, bar, scaled, SERIES_1))
        if count:
            body.append(_text(x + bar / 2, baseline - scaled - 6, count, size=10,
                              anchor="middle", fill=TEXT_SECONDARY))
        body.append(_text(x + bar / 2, baseline + 16, f"{low:.0%}", size=9, anchor="middle"))

    body.append(_text(width - 24, height - 12, "lower bound of each band", size=10,
                      anchor="end", fill=TEXT_SECONDARY))
    return _svg(width, height, "".join(body), "Distribution of mutation scores")


def missing_categories(records):
    """For each category of input, how many problems never try it."""
    from analysis import CATEGORIES

    counts = [(category, sum(1 for record in records
                             if category in record["categories_missing"]))
              for category in CATEGORIES]
    counts.sort(key=lambda pair: pair[1], reverse=True)

    width = 560
    left, top = 92, 54
    band = MAX_BAR + 10
    height = top + band * len(counts) + 34
    plot = width - left - 54
    total = len(records) or 1

    body = [_text(left - 78, 24, "Categories of input that a suite never tries", size=13,
                  fill=TEXT_PRIMARY, weight="600"),
            _text(left - 78, 40, f"Out of {len(records)} problems measured", size=11,
                  fill=TEXT_SECONDARY)]

    for index, (category, count) in enumerate(counts):
        y = top + index * band
        body.append(_text(left - 8, y + 16, category, anchor="end", fill=TEXT_PRIMARY))
        body.append(_bar_right(left, y, plot * count / total, MAX_BAR - 2, SERIES_1))
        body.append(_text(left + plot * count / total + 6, y + 16, count, size=10,
                          fill=TEXT_SECONDARY))

    return _svg(width, height, "".join(body), "Categories of input never exercised")


def write_all(records, out_directory):
    """Writes every chart; returns the file names."""
    if not records:
        return []
    charts = {
        # Sixty-odd rows will not fit on a page, so the figure shows the weakest end; the full
        # table is results.csv
        "mutation_vs_coverage.svg": mutation_vs_coverage(records, limit=12),
        # A shorter, thicker version that stays legible when projected on a slide
        "mutation_vs_coverage_top.svg": mutation_vs_coverage(records, limit=6, band=18),
        "mutation_score_distribution.svg": mutation_score_distribution(records),
        "missing_categories.svg": missing_categories(records),
    }
    import os
    for name, content in charts.items():
        with open(os.path.join(out_directory, name), "w", encoding="utf-8") as target:
            target.write(content)
    return list(charts)
