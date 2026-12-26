"""Running JaCoCo and PIT over a generated project, and reading their reports."""

import os
import subprocess
import xml.etree.ElementTree as ET

JACOCO_REPORT = "target/site/jacoco/jacoco.csv"
PITEST_REPORT = "target/pit-reports/mutations.xml"
SUREFIRE_REPORTS = "target/surefire-reports"

# A mutant that PIT could not kill. NO_COVERAGE means the tests never reach the mutated
# line at all, which is a stronger complaint than a mutant that is reached and missed.
SURVIVING_STATUSES = ("SURVIVED", "NO_COVERAGE")


class MavenError(RuntimeError):
    pass


class MavenTimeout(MavenError):
    """Maven did not finish in time.

    A wrong program is the usual reason: a mutant of a loop condition can stop the loop from
    ending at all, and then the benchmark's suite never returns a verdict. PIT handles this
    itself, by giving up on a mutant and counting it as killed; the wrong-program check has
    to do the same.
    """


def _maven(project, goals, timeout=600):
    """Runs Maven in the given project. Returns its combined output."""
    environment = dict(os.environ)
    # Keep every run on the same JDK, whatever the shell happens to be set to
    if "JAVA_HOME" not in environment:
        for candidate in ("/opt/homebrew/opt/openjdk@21", "/usr/lib/jvm/temurin-21-jdk"):
            if os.path.isdir(candidate):
                environment["JAVA_HOME"] = candidate
                break

    try:
        finished = subprocess.run(["mvn", "-B", "-q", *goals],
                                  cwd=project, env=environment, timeout=timeout,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    except subprocess.TimeoutExpired as expired:
        raise MavenTimeout(f"mvn {' '.join(goals)} did not finish within {timeout}s "
                           f"in {project}") from expired
    if finished.returncode != 0:
        raise MavenError(f"mvn {' '.join(goals)} failed in {project}:\n{finished.stdout[-3000:]}")
    return finished.stdout


def suite_passes(project):
    """Whether the benchmark's own suite passes, read from the surefire report.

    The report is read instead of Maven's exit code, because the generated pom tells
    surefire not to fail the build on a failing test: a deliberately wrong solution is
    supposed to fail, and the run should carry on.
    """
    reports = os.path.join(project, SUREFIRE_REPORTS)
    for name in os.listdir(reports):
        if name.startswith("TEST-") and name.endswith(".xml"):
            suite = ET.parse(os.path.join(reports, name)).getroot()
            failures = int(suite.get("failures", 0)) + int(suite.get("errors", 0))
            if failures:
                return False
    return True


def coverage(project):
    """Statement and branch coverage of Solution, from JaCoCo's CSV report."""
    path = os.path.join(project, JACOCO_REPORT)
    with open(path, encoding="utf-8") as report:
        header = report.readline().strip().split(",")
        for line in report:
            row = dict(zip(header, line.strip().split(",")))
            if row["CLASS"] != "Solution":
                continue
            instructions_missed = int(row["INSTRUCTION_MISSED"])
            instructions_covered = int(row["INSTRUCTION_COVERED"])
            branches_missed = int(row["BRANCH_MISSED"])
            branches_covered = int(row["BRANCH_COVERED"])
            return {
                "instructions_covered": instructions_covered,
                "instructions_total": instructions_covered + instructions_missed,
                "instruction_coverage": _ratio(instructions_covered,
                                               instructions_covered + instructions_missed),
                "branches_covered": branches_covered,
                "branches_total": branches_covered + branches_missed,
                # A method with no branch at all is reported as fully covered: there is
                # nothing there for a test to miss
                "branch_coverage": _ratio(branches_covered, branches_covered + branches_missed),
            }
    raise MavenError(f"JaCoCo reported no class Solution in {path}")


def mutation(project):
    """The mutation score of Solution, and every mutant that lived, from PIT's XML report."""
    path = os.path.join(project, PITEST_REPORT)
    mutants = ET.parse(path).getroot()

    killed = 0
    survivors = []
    total = 0
    for mutant in mutants:
        status = mutant.get("status")
        # A mutant that does not compile or cannot run tells us nothing about the tests
        if status in ("NON_VIABLE", "RUN_ERROR", "MEMORY_ERROR"):
            continue
        total += 1
        if status in SURVIVING_STATUSES:
            survivors.append({
                "status": status,
                "line": int(mutant.findtext("lineNumber")),
                "mutator": mutant.findtext("mutator").rsplit(".", 1)[-1],
                "description": mutant.findtext("description"),
                "method": mutant.findtext("mutatedMethod"),
            })
        else:
            # KILLED and TIMED_OUT both mean the tests noticed
            killed += 1

    return {
        "mutants_total": total,
        "mutants_killed": killed,
        "mutants_survived": len(survivors),
        "mutation_score": _ratio(killed, total),
    }, survivors


def _ratio(part, whole):
    """A fraction in [0, 1]; nothing to measure counts as fully covered."""
    return 1.0 if whole == 0 else part / whole


def run_tests_with_coverage(project, timeout=600):
    """Compiles, runs the benchmark's suite and collects coverage."""
    _maven(project, ["test"], timeout=timeout)
    return suite_passes(project), coverage(project)


def run_mutation_testing(project):
    """Runs PIT. Must come after run_tests_with_coverage, which compiles the project."""
    _maven(project, ["org.pitest:pitest-maven:mutationCoverage"])
    return mutation(project)
