#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 <sat|unsat> <SMT-LIB input> [additional inputs ...]" >&2
  exit 2
fi

expected="$1"
shift

case "$expected" in
  sat|unsat) ;;
  *)
    echo "Expected result must be sat|unsat, got: $expected" >&2
    exit 2
    ;;
esac

z3_bin="${Z3_BIN:-z3}"
tmp_input="$(mktemp)"
tmp_output="$(mktemp)"
trap 'rm -f "$tmp_input" "$tmp_output"' EXIT

echo "Checking expected $expected: $*"

# Combine the files into one solver problem. Each source file may declare
# its own logic and check-sat; omit those commands and add one final check.
for input in "$@"; do
  if [[ ! -f "$input" ]]; then
    echo "ERROR: input file not found: $input" >&2
    exit 2
  fi

  sed -E \
    -e '/^[[:space:]]*\(set-logic[[:space:]]+[^)]*\)[[:space:]]*(;.*)?$/d' \
    -e '/^[[:space:]]*\(check-sat\)[[:space:]]*(;.*)?$/d' \
    -e '/^[[:space:]]*\(get-model\)[[:space:]]*(;.*)?$/d' \
    "$input" >> "$tmp_input"
  printf '\n' >> "$tmp_input"
done

printf '(check-sat)\n' >> "$tmp_input"

if ! "$z3_bin" -T:30 "$tmp_input" >"$tmp_output" 2>&1; then
  cat "$tmp_output" >&2
  echo "Z3 exited unsuccessfully" >&2
  exit 1
fi

cat "$tmp_output"

mapfile -t statuses < <(
  grep -E '^(sat|unsat|unknown)$' "$tmp_output" || true
)

if (( ${#statuses[@]} != 1 )); then
  echo "ERROR: expected exactly one Z3 check-sat result; got ${#statuses[@]}" >&2
  exit 1
fi

if [[ "${statuses[0]}" != "$expected" ]]; then
  echo "FAIL: expected '$expected', got '${statuses[0]}'" >&2
  exit 1
fi

echo "PASS: observed 1 result, equal to $expected"
