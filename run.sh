#!/usr/bin/env bash
# The single command that reproduces every result in the report.
#
#   ./run.sh                 the 40 problems the report is based on
#   ./run.sh --all           all 164 Java problems (slow: roughly an hour)
#   ./run.sh --tasks Java/0  one or more specific problems
#
# Everything is written to results/: results.csv, results.json and the charts.
set -euo pipefail

cd "$(dirname "$0")"

# Maven needs a JDK, and the generated projects are compiled for Java 21
if [ -z "${JAVA_HOME:-}" ]; then
  for candidate in /opt/homebrew/opt/openjdk@21 /usr/lib/jvm/temurin-21-jdk /usr/lib/jvm/java-21-openjdk; do
    if [ -d "$candidate" ]; then export JAVA_HOME="$candidate"; break; fi
  done
fi
export PATH="${JAVA_HOME:+$JAVA_HOME/bin:}$PATH"

for tool in mvn java python3; do
  command -v "$tool" >/dev/null || { echo "$tool is required but was not found" >&2; exit 1; }
done

if [ "$#" -eq 0 ]; then
  set -- --sample 40
fi

exec python3 tool/evaluate.py "$@"
