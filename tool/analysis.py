"""Reading the benchmark's test source: input-space analysis and simple static metrics.

Mutation testing and coverage both run the tests. The measures here instead read the text of
the test suite, and ask a different question: which kinds of input does the suite try at all?

These are deliberately simple, syntactic rules over the test source. They are heuristics, not
a parser, and the report says so among the threats to validity. Their purpose is to point at
whole categories that a suite never exercises, which is a complaint that mutation testing
cannot make on its own: a category that is missing from every case cannot show up as a
surviving mutant unless some line of the solution happens to depend on it.
"""

import re

# The categories of input that the project description suggests
CATEGORIES = ("empty", "single", "boundary", "duplicate", "negative", "large", "invalid")

# An empty collection or string, written in any of the ways the benchmark uses
EMPTY_PATTERNS = (
    r"Arrays\s*\.\s*asList\s*\(\s*\)",
    r"List\s*\.\s*of\s*\(\s*\)",
    r"new\s+ArrayList\s*<[^>]*>\s*\(\s*\)",
    r"new\s+int\s*\[\s*\]\s*\{\s*\}",
    r'""',
)

# A collection with exactly one element
SINGLE_PATTERNS = (
    r"Arrays\s*\.\s*asList\s*\(\s*[^(),]+\s*\)",
    r"List\s*\.\s*of\s*\(\s*[^(),]+\s*\)",
)

# Values that sit on a boundary: zero, plus or minus one, and the extremes of the int range
BOUNDARY_PATTERNS = (
    r"(?<![\w.])0(?![\w.])",
    r"(?<![\w.])-?1(?![\w.])",
    r"Integer\s*\.\s*(MAX|MIN)_VALUE",
    r"Long\s*\.\s*(MAX|MIN)_VALUE",
)

# A minus sign that starts a literal, and not a subtraction. Telling them apart needs the
# character before it, so this is done in _has_negative_literal rather than by one pattern.
OPERAND_ENDINGS = ")]}"

# The benchmark promises valid inputs, so this one is nearly always absent
INVALID_PATTERNS = (r"(?<![\w.])null(?![\w.])",)

# A number is "large" from four digits up; a collection or string is large from twenty up
LARGE_NUMBER_PATTERN = r"(?<![\w.])\d{4,}(?![\w.])"
LARGE_COLLECTION_SIZE = 20
LARGE_STRING_LENGTH = 20

# A string literal, with no escapes: enough for the benchmark's test code
STRING_LITERAL_PATTERN = r'"((?:[^"\\\n]|\\.)*)"'


def _string_literals(source):
    """Every string literal in the source, without its quotes."""
    return re.findall(STRING_LITERAL_PATTERN, source)


def _without_string_literals(source):
    """The source with every string literal emptied.

    The numeric rules below run on this, so that the digits of a string such as "111000"
    are not mistaken for a large number.
    """
    return re.sub(STRING_LITERAL_PATTERN, '""', source)


def _has_negative_literal(code):
    """Whether the code holds a negative number, as opposed to a subtraction.

    Both are a minus sign in front of a digit. What separates them is what comes before: a
    subtraction follows a value, so a minus that follows an identifier, a digit or a closing
    bracket is an operator and not a sign.
    """
    for match in re.finditer(r"-\s*\d", code):
        before = code[:match.start()].rstrip()
        if not before:
            return True
        last = before[-1]
        if not (last.isalnum() or last == "_" or last == "." or last in OPERAND_ENDINGS):
            return True
    return False


def solution_method_name(problem):
    """The name of the method that the problem asks for, taken from its declaration."""
    # The last method signature of the declaration is the one the solution implements
    signatures = re.findall(r"\b(?:public|private|protected)\s+[\w<>\[\],.\s]+?\s+(\w+)\s*\(",
                            problem["declaration"])
    return signatures[-1] if signatures else None


def method_call_sites(problem):
    """How many places in the suite call the method under test.

    This is not the same as the number of cases. In most HumanEval-X suites it is: the cases
    are the elements of one list of booleans, one call each. But a suite that calls the
    method inside a loop, as Java/32 does over a hundred random polynomials, runs far more
    cases than it has call sites. calls_in_loop below says which kind a suite is.
    """
    name = solution_method_name(problem)
    if name is None:
        return 0
    return len(re.findall(r"\.\s*" + re.escape(name) + r"\s*\(", problem["test"]))


def calls_in_loop(problem):
    """Whether the suite calls the method under test from inside a loop.

    Such a suite generates its cases rather than listing them, so its call-site count says
    little about how much it actually exercises.
    """
    return bool(re.search(r"\b(for|while)\s*\(", problem["test"]))


def assertion_count(problem):
    """How many assertions the suite makes.

    This is the measure that says the most about HumanEval-X: however many cases a suite
    checks, it collects them into a single list and throws one AssertionError, so the whole
    suite is one assertion and reports one verdict.
    """
    return (len(re.findall(r"\bassert\b", problem["test"]))
            + len(re.findall(r"throw\s+new\s+AssertionError", problem["test"])))


def _largest_collection(source):
    """The size of the longest collection literal in the source."""
    largest = 0
    for arguments in re.findall(r"(?:asList|List\s*\.\s*of)\s*\((.*?)\)", source, re.DOTALL):
        if arguments.strip():
            largest = max(largest, arguments.count(",") + 1)
    for arguments in re.findall(r"\{([^{}]*)\}", source):
        if arguments.strip():
            largest = max(largest, arguments.count(",") + 1)
    return largest


def _has_duplicate_argument(source):
    """Whether any collection literal repeats a value.

    Equal values are what separates "smaller than" from "no greater than", so a suite that
    never repeats a value leaves that distinction untested.
    """
    for arguments in re.findall(r"(?:asList|List\s*\.\s*of)\s*\((.*?)\)", source, re.DOTALL):
        values = [value.strip() for value in arguments.split(",") if value.strip()]
        if len(values) != len(set(values)):
            return True
    return False


def input_space(problem):
    """Which categories of input the suite exercises, and which it never does."""
    source = problem["test"]
    code = _without_string_literals(source)
    strings = _string_literals(source)

    present = {
        # An empty list, an empty array or an empty string
        "empty": (any(re.search(pattern, source) for pattern in EMPTY_PATTERNS)
                  or any(text == "" for text in strings)),
        # A collection of one element, or a string of one character
        "single": (any(re.search(pattern, code) for pattern in SINGLE_PATTERNS)
                   or any(len(text) == 1 for text in strings)),
        "boundary": any(re.search(pattern, code) for pattern in BOUNDARY_PATTERNS),
        "duplicate": _has_duplicate_argument(source),
        "negative": _has_negative_literal(code),
        "large": (bool(re.search(LARGE_NUMBER_PATTERN, code))
                  or _largest_collection(code) >= LARGE_COLLECTION_SIZE
                  or any(len(text) >= LARGE_STRING_LENGTH for text in strings)),
        "invalid": any(re.search(pattern, code) for pattern in INVALID_PATTERNS),
    }
    return {
        "categories_present": sorted(name for name, found in present.items() if found),
        "categories_missing": sorted(name for name, found in present.items() if not found),
        "category_coverage": sum(present.values()) / len(CATEGORIES),
        "largest_collection": _largest_collection(source),
    }


def static_metrics(problem):
    """The simple counts: cases, assertions, and the size of the suite."""
    call_sites = method_call_sites(problem)
    assertions = assertion_count(problem)
    return {
        "method_call_sites": call_sites,
        "assertions": assertions,
        "calls_in_loop": calls_in_loop(problem),
        # How much hides behind one verdict: the suite reports pass or fail once, however
        # many cases it checked
        "call_sites_per_assertion": call_sites / assertions if assertions else 0.0,
        "test_lines": len(problem["test"].strip().splitlines()),
    }
