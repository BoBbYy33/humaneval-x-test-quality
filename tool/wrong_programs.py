"""Turning a surviving mutant into a wrong program, and checking that the suite accepts it.

PIT already reports which mutants survived, but a report is a claim about the tests. The
project asks for concrete examples of wrong programs that the tests fail to catch, so this
module edits the reference solution itself, in the way the surviving mutant describes, and
runs the benchmark's suite against the result. A variant that the suite accepts is a program
that HumanEval-X would count as a correct answer even though it is not the reference.
"""

import os

import distinguish
import measure
import project

# How each kind of mutant is written back into the source. PIT's conditionals-boundary
# mutator moves the edge of a comparison, which is the classic off-by-one fault.
BOUNDARY_REPLACEMENTS = (("<=", "<"), (">=", ">"), ("<", "<="), (">", ">="))
MATH_REPLACEMENTS = (("+", "-"), ("-", "+"), ("*", "/"), ("/", "*"))

# A wrong program that loops forever is caught by this, rather than by waiting ten minutes
WRONG_PROGRAM_TIMEOUT = 120

# The mutators this module knows how to reproduce in source
REPRODUCIBLE = {
    "ConditionalsBoundaryMutator": BOUNDARY_REPLACEMENTS,
    "MathMutator": MATH_REPLACEMENTS,
}


def _edited_line(line, replacements):
    """Applies the first replacement that fits, and returns the new line, or None.

    The two-character operators are tried first, so that "<=" is not read as a "<".
    """
    for original, replacement in replacements:
        # Only touch an operator that stands on its own
        index = line.find(original)
        while index != -1:
            after = line[index + len(original):index + len(original) + 1]
            before = line[max(0, index - 1):index]
            if after not in "=<>" and before not in "=<>!+-*/":
                return line[:index] + replacement + line[index + len(original):]
            index = line.find(original, index + 1)
    return None


def variants_from(problem, survivors):
    """Wrong programs built from the surviving mutants, as (label, source) pairs."""
    source_lines = project.solution_source(problem).splitlines(keepends=True)

    variants = []
    seen = set()
    for survivor in survivors:
        replacements = REPRODUCIBLE.get(survivor["mutator"])
        if replacements is None:
            continue
        index = survivor["line"] - 1
        if not 0 <= index < len(source_lines):
            continue

        edited = _edited_line(source_lines[index], replacements)
        if edited is None or edited == source_lines[index]:
            continue

        variant = list(source_lines)
        variant[index] = edited
        text = "".join(variant)
        if text in seen:
            continue
        seen.add(text)
        variants.append({
            "label": f"line {survivor['line']}: {survivor['description']}",
            "line": survivor["line"],
            "mutator": survivor["mutator"],
            "original_line": source_lines[index].strip(),
            "changed_line": edited.strip(),
            "source": text,
        })
    return variants


def check(problem, survivors, work_directory):
    """Builds each wrong program, then asks two separate questions about it.

    First, does the benchmark's suite accept it? Second - and this is the one that matters -
    is it actually a different program? A mutant the suite accepts is only evidence of a weak
    test if the edit changed the behaviour at all. Plenty do not: in Java/0, widening the outer
    loop to `i <= numbers.size()` runs one extra iteration whose inner loop body never executes,
    so the program computes exactly the same answers. Counting that as a fault the benchmark
    missed would be wrong.

    So each accepted variant goes to distinguish.search, which hunts for an input where the
    variant and the reference disagree. A variant with such an input is a proven fault, and the
    input is precisely the test case the benchmark is missing.
    """
    results = []
    for number, variant in enumerate(variants_from(problem, survivors)):
        directory = os.path.join(work_directory, "wrong", f"{number}")
        os.makedirs(directory, exist_ok=True)
        built = project.write(problem, directory, solution=variant["source"])
        timed_out = False
        try:
            accepted, _ = measure.run_tests_with_coverage(built, timeout=WRONG_PROGRAM_TIMEOUT)
        except measure.MavenTimeout:
            # The wrong program never finishes, so the suite never accepts it. A hang is a
            # real way for a suite to catch a fault, and PIT counts it the same way.
            accepted, timed_out = False, True
        except measure.MavenError:
            # A variant that does not compile is not a counter-example
            continue
        record = {key: variant[key] for key in
                  ("label", "line", "mutator", "original_line", "changed_line")}
        record |= {"suite_accepts_it": accepted, "timed_out": timed_out,
                   "distinguishing_input": None, "proven_wrong": False}
        if accepted:
            difference = distinguish.search(
                problem, project.solution_source(problem), variant["source"],
                os.path.join(directory, "differ"))
            if difference:
                record["distinguishing_input"] = difference
                record["proven_wrong"] = True
        results.append(record)
    return results
