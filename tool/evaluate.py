"""The evaluation tool: measures how good the tests of HumanEval-X problems are.

For every problem it builds a small Maven project and reports, from the tool's own output:

  * mutation testing (PIT)   - how many faulty versions of the reference solution the
                               benchmark's suite detects, and which ones it misses
  * code coverage (JaCoCo)   - which statements and branches the suite reaches
  * input-space analysis     - which categories of input the suite never tries
  * static metrics           - how many cases and assertions the suite has
  * wrong programs           - surviving mutants rebuilt as real programs, with the
                               benchmark's own suite run against each of them

Run it through run.sh, or directly:

    python3 tool/evaluate.py --tasks Java/0 Java/2 Java/11
    python3 tool/evaluate.py --sample 30
    python3 tool/evaluate.py --all
"""

import argparse
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import analysis
import charts
import dataset
import measure
import project
import wrong_programs

CSV_COLUMNS = [
    "task_id", "method", "suite_passes",
    "mutation_score", "mutants_total", "mutants_killed", "mutants_survived",
    "instruction_coverage", "branch_coverage", "branches_total",
    "method_call_sites", "assertions", "calls_in_loop", "call_sites_per_assertion",
    "category_coverage", "categories_missing",
    "wrong_programs_built", "wrong_programs_accepted", "wrong_programs_proven",
]


def evaluate_one(problem, work_directory, build_wrong_programs=True):
    """Every measure for one problem, as a flat dict."""
    task_id = problem["task_id"]
    built = project.write(problem, work_directory)

    suite_passes, coverage = measure.run_tests_with_coverage(built)
    mutation, survivors = measure.run_mutation_testing(built)

    wrong = []
    if build_wrong_programs and survivors:
        wrong = wrong_programs.check(problem, survivors,
                                     os.path.join(work_directory, project.directory_name(task_id)))

    record = {
        "task_id": task_id,
        "method": analysis.solution_method_name(problem),
        # The reference solution must pass its own suite; anything else means the harness
        # itself is wrong, not the benchmark
        "suite_passes": suite_passes,
        **mutation,
        **coverage,
        **analysis.static_metrics(problem),
        **analysis.input_space(problem),
        "surviving_mutants": survivors,
        "wrong_programs": wrong,
        "wrong_programs_built": len(wrong),
        "wrong_programs_accepted": sum(1 for variant in wrong if variant["suite_accepts_it"]),
        # Accepted AND shown to compute a different answer on some input: a real fault the
        # benchmark misses, rather than an edit that left the behaviour alone
        "wrong_programs_proven": sum(1 for variant in wrong if variant["proven_wrong"]),
    }
    return record


def _csv_row(record):
    row = {column: record.get(column, "") for column in CSV_COLUMNS}
    row["categories_missing"] = " ".join(record.get("categories_missing", []))
    for column in ("mutation_score", "instruction_coverage", "branch_coverage",
                   "category_coverage", "call_sites_per_assertion"):
        if isinstance(row[column], float):
            row[column] = f"{row[column]:.4f}"
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tasks", nargs="+", help="task ids, e.g. Java/0 Java/2")
    parser.add_argument("--sample", type=int, metavar="N",
                        help="the first N problems of the dataset")
    parser.add_argument("--all", action="store_true", help="all 164 problems (slow)")
    parser.add_argument("--data", default="data", help="where the dataset is cached")
    parser.add_argument("--work", default="work", help="where generated projects are built")
    parser.add_argument("--out", default="results", help="where the results are written")
    parser.add_argument("--no-wrong-programs", action="store_true",
                        help="skip rebuilding surviving mutants as real programs")
    arguments = parser.parse_args(argv)

    problems, digest = dataset.load(arguments.data)

    if arguments.all:
        task_ids = list(problems)
    elif arguments.sample:
        task_ids = list(problems)[:arguments.sample]
    elif arguments.tasks:
        task_ids = arguments.tasks
    else:
        parser.error("choose --tasks, --sample or --all")

    unknown = [task_id for task_id in task_ids if task_id not in problems]
    if unknown:
        parser.error(f"no such problems: {unknown}")

    os.makedirs(arguments.out, exist_ok=True)
    os.makedirs(arguments.work, exist_ok=True)

    records = []
    failures = []
    started = time.time()
    for number, task_id in enumerate(task_ids, start=1):
        print(f"[{number}/{len(task_ids)}] {task_id}", end=" ", flush=True)
        try:
            record = evaluate_one(problems[task_id], arguments.work,
                                  build_wrong_programs=not arguments.no_wrong_programs)
        except (measure.MavenError, Exception) as failure:  # noqa: BLE001 - reported below
            print(f"skipped ({type(failure).__name__})")
            failures.append({"task_id": task_id, "error": str(failure)[:500]})
            continue
        records.append(record)
        print(f"mutation {record['mutation_score']:.0%}, "
              f"branches {record['branch_coverage']:.0%}, "
              f"{record['wrong_programs_proven']} proven wrong program(s)")

    results = {
        "dataset": {"url": dataset.DATASET_URL, "sha256": digest, "problems": len(problems)},
        "tooling": {
            "mutation_testing": f"PIT {project.PITEST_VERSION}, mutators {project.MUTATORS}",
            "coverage": f"JaCoCo {project.JACOCO_VERSION}",
            "tests": f"JUnit {project.JUNIT_VERSION}",
        },
        "evaluated": len(records),
        "seconds": round(time.time() - started, 1),
        "failures": failures,
        "problems": records,
    }

    with open(os.path.join(arguments.out, "results.json"), "w", encoding="utf-8") as target:
        json.dump(results, target, indent=2)

    with open(os.path.join(arguments.out, "results.csv"), "w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for record in records:
            writer.writerow(_csv_row(record))

    charts.write_all(records, arguments.out)
    _print_summary(records, failures, arguments.out)
    return 0 if not failures else 1


def _print_summary(records, failures, out):
    if not records:
        print("\nnothing was evaluated")
        return
    print(f"\n{'task':10} {'mutation':>9} {'branches':>9} {'calls':>6} {'missing categories'}")
    for record in sorted(records, key=lambda r: r["mutation_score"]):
        print(f"{record['task_id']:10} {record['mutation_score']:>8.0%} "
              f"{record['branch_coverage']:>8.0%} {record['method_call_sites']:>6} "
              f"{' '.join(record['categories_missing'])}")

    accepted = sum(record["wrong_programs_accepted"] for record in records)
    proven = sum(record["wrong_programs_proven"] for record in records)
    # A solution with no branch at all is reported as fully covered, because there is
    # nothing there for a test to miss. Averaging those in would flatter the benchmark,
    # so the mean below is over the solutions that do branch.
    branching = [r for r in records if r["branches_total"] > 0]
    full_coverage = [r for r in branching if r["branch_coverage"] == 1.0]
    missed = [r for r in full_coverage if r["mutation_score"] < 1.0]
    print(f"\n{len(records)} problems evaluated")
    print(f"  mean mutation score  {sum(r['mutation_score'] for r in records) / len(records):.1%}")
    if branching:
        print(f"  mean branch coverage {sum(r['branch_coverage'] for r in branching) / len(branching):.1%}"
              f"  (over the {len(branching)} solutions that have a branch)")
    print(f"  {len(missed)} of the {len(full_coverage)} problems with full branch coverage "
          f"still miss at least one mutant")
    print(f"  {accepted} wrong programs were built and accepted by the benchmark's own tests,")
    print(f"  of which {proven} are proven to compute a different answer on some input")
    if failures:
        print(f"  {len(failures)} problems could not be measured")
    print(f"\nwritten to {out}/results.csv, {out}/results.json and {out}/*.svg")


if __name__ == "__main__":
    raise SystemExit(main())
