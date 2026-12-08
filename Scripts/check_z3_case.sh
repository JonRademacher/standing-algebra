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
tmp_input="$(mktemp --suffix=.smt2)"
tmp_output="$(mktemp)"
trap 'rm -f "$tmp_input" "$tmp_output"' EXIT

echo "Checking expected $expected: $*"

: > "$tmp_input"
for input in "$@"; do
  cat "$input" >> "$tmp_input"
  printf '\n' >> "$tmp_input"
done

if ! "$z3_bin" -T:30 "$tmp_input" >"$tmp_output" 2>&1; then
  cat "$tmp_output" >&2
  echo "Z3 exited unsuccessfully" >&2
  exit 1
fi

cat "$tmp_output"

mapfile -t statuses < <(
  grep -E '^(sat|unsat|unknown)$' "$tmp_output" || true
)

if (( ${#statuses[@]} == 0 )); then
  echo "ERROR: Z3 produced no check-sat result" >&2
  exit 1
fi

for status in "${statuses[@]}"; do
  if [[ "$status" != "$expected" ]]; then
    echo "FAIL: expected only '$expected', got '$status'" >&2
    exit 1
  fi
done

echo "PASS: observed ${#statuses[@]} result(s), all equal to $expected"
