"""Loading the HumanEval-X problems.

The dataset is not kept in this repository. It is downloaded once, from the copy that the
authors of HumanEval-X publish on Hugging Face, and cached under data/.
"""

import hashlib
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

# The Java split of THUDM/humaneval-x: one JSON object per line, 164 problems
DATASET_URL = ("https://huggingface.co/datasets/THUDM/humaneval-x/resolve/main"
               "/data/java/data/humaneval.jsonl")
DATASET_FILE = "humaneval_java.jsonl"
EXPECTED_PROBLEMS = 164

# Every problem carries these fields; see section 2 of the project description
FIELDS = ("task_id", "prompt", "declaration", "canonical_solution", "test", "example_test")


def dataset_path(data_directory):
    return os.path.join(data_directory, DATASET_FILE)


def download_if_missing(data_directory):
    """Downloads the dataset into data_directory unless it is already there.

    Returns the path of the file and its SHA-256, so that a run can state exactly which
    copy of the benchmark it measured.
    """
    path = dataset_path(data_directory)
    if not os.path.exists(path):
        os.makedirs(data_directory, exist_ok=True)
        print(f"Downloading the Java problems of HumanEval-X from {DATASET_URL}")
        _download(DATASET_URL, path)

    with open(path, "rb") as source:
        digest = hashlib.sha256(source.read()).hexdigest()
    return path, digest


def _download(url, path):
    """Downloads url to path.

    Some Python installations (notably the python.org build for macOS) ship without a
    bundle of certificate authorities, and then urllib cannot verify an https certificate.
    Rather than turn verification off, we fall back to curl, which uses the certificates of
    the operating system.
    """
    try:
        with urllib.request.urlopen(url, timeout=120) as response:
            content = response.read()
        with open(path, "wb") as target:
            target.write(content)
        return
    except (urllib.error.URLError, TimeoutError) as failure:
        if shutil.which("curl") is None:
            raise
        print(f"  urllib could not fetch it ({failure}); trying curl")

    subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "180", "-o", path, url],
                   check=True)


def load(data_directory):
    """Returns the problems as a dict from task_id to the problem, e.g. "Java/0"."""
    path, digest = download_if_missing(data_directory)

    problems = {}
    with open(path, encoding="utf-8") as source:
        for line in source:
            line = line.strip()
            if not line:
                continue
            problem = json.loads(line)
            missing = [field for field in FIELDS if field not in problem]
            if missing:
                raise ValueError(f"{problem.get('task_id')} is missing the fields {missing}")
            problems[problem["task_id"]] = problem

    if len(problems) != EXPECTED_PROBLEMS:
        raise ValueError(f"expected {EXPECTED_PROBLEMS} problems, found {len(problems)}")
    return problems, digest
