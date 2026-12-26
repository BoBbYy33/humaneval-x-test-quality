# How good are the tests in HumanEval-X?

Benchmarks such as [HumanEval-X](https://huggingface.co/datasets/THUDM/humaneval-x) judge an
AI model's code by whether it passes the benchmark's tests. That verdict is only worth as much
as the tests are. This repository holds a tool that measures how good the tests of the Java
problems actually are, and the results it produced.

The tool reports, for each problem it is given:

| Measure | Tool | What it answers |
|---|---|---|
| Mutation testing | PIT 1.17.4 (`STRONGER` mutators) | How many faulty versions of the reference solution does the suite detect? |
| Code coverage | JaCoCo 0.8.12 | Which statements and branches does the suite reach? |
| Input-space analysis | written here, `tool/analysis.py` | Which categories of input does the suite never try? |
| Static metrics | written here, `tool/analysis.py` | How many call sites and assertions does the suite have? |
| Wrong programs | written here, `tool/wrong_programs.py` | Rebuilds each surviving mutant as a real program and runs the benchmark's own suite against it |

The last one is what turns a report into evidence: a wrong program that the suite accepts is a
program HumanEval-X would count as a correct answer.

## Requirements

* A JDK 21 (the generated projects are compiled with `--release 21`)
* Apache Maven 3.9 or later, on the `PATH`
* Python 3.9 or later — **no Python packages are needed**, the charts are written as plain SVG

On macOS: `brew install openjdk@21 maven`. On Debian or Ubuntu:
`sudo apt install openjdk-21-jdk maven`.

Maven downloads JUnit, JaCoCo and PIT into `~/.m2` on the first run, so that run needs a
network connection and takes a few minutes longer than the rest.

## Reproducing the results

```
./run.sh
```

That is the whole thing. It downloads the Java split of HumanEval-X into `data/` if it is not
there already, builds one small Maven project per problem under `work/`, runs the measurements
and writes everything to `results/`.

| Also available | |
|---|---|
| `./run.sh --all` | all 164 Java problems (roughly an hour) |
| `./run.sh --tasks Java/0 Java/32` | only the problems named |
| `./run.sh --sample 40` | the first 40 problems — the default, and what the report uses |
| `./run.sh --no-wrong-programs` | skip rebuilding surviving mutants (faster) |

## Output

Everything lands in `results/`:

* `results.csv` — one row per problem: mutation score, coverage, call-site and assertion counts,
  the categories of input that are missing, and how many wrong programs the suite accepted.
  This is also the table view of the charts.
* `results.json` — the same, plus every surviving mutant and every wrong program that was
  built, and the SHA-256 of the exact copy of the dataset that was measured.
* `mutation_vs_coverage.svg`, `mutation_vs_coverage_top.svg`,
  `mutation_score_distribution.svg`, `missing_categories.svg`

## The report and the slides

```
python3 build_docs.py
```

Rebuilds `report/report.pdf` and `slides/slides.pdf` from `results/`. Every figure in them that can
change — the charts, the problem counts, the dataset hash — is substituted in at build time, so the
documents cannot drift away from the data they describe. The sources are plain HTML
(`report/report.html`, `slides/slides.html`) and headless Chrome prints them; if Chrome is not
installed the script writes the HTML and tells you to print it yourself.

## How it works

Two facts about the benchmark shape the whole tool.

**The problems are written in the default package, and the solution class is always called
`Solution`.** Each problem therefore gets a Maven project of its own, generated under `work/`,
so that the reports of one problem can never be read as another's.

**The benchmark's tests are not JUnit tests.** The `test` field of a problem is a class `Main`
with a `main` method that evaluates every case into one list of booleans and throws an
`AssertionError` if any of them is false. JaCoCo and PIT are both built to drive JUnit, so the
generated project adds a JUnit test that calls that `main` method; it passes exactly when the
benchmark's suite passes. This is also a result in itself, and the report discusses it: a suite
of twelve cases still reports a single pass-or-fail verdict.

| File | What it does |
|---|---|
| `tool/evaluate.py` | the driver and the command-line interface |
| `tool/dataset.py` | downloads and loads the problems, and records their SHA-256 |
| `tool/project.py` | writes the Maven project for one problem |
| `tool/measure.py` | runs Maven, and reads JaCoCo's CSV and PIT's XML |
| `tool/analysis.py` | input-space analysis and the static metrics |
| `tool/wrong_programs.py` | rebuilds surviving mutants as real programs and re-runs the suite |
| `tool/charts.py` | writes the charts as SVG |
| `build_docs.py` | builds the report and the slides from the results |

## Credits

* **HumanEval-X** — Qinkai Zheng et al., *CodeGeeX: A Pre-Trained Model for Code Generation*,
  KDD 2023. Dataset: `THUDM/humaneval-x` on Hugging Face. Only the Java split is used, and it
  is downloaded at run time rather than redistributed here.
* **PIT** (pitest.org) for mutation testing, with `pitest-junit5-plugin`.
* **JaCoCo** (jacoco.org) for statement and branch coverage.
* **JUnit 5** (junit.org) as the test framework the generated wrapper uses.

The input-space analysis, the static metrics, the wrong-program check, the project generator
and the charts were written for this project.
