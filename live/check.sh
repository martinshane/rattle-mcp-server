#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Adapted from martinshane/rattle-https-tls
# scripts/check-tls-axioms.sh and scripts/check-anchors.sh.
# Offline checks of the generated inputs and conditional verdicts.

set -euo pipefail
export LC_ALL=C

test "$PWD" = /opt/site
test -f /.dockerenv
test ! -e .git

python3 -B live_mutations.py --audit

jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2
flags=(--config=recheck "--jobs=$jobs")
runner=(bazel)
if [[ ${RATTLE_CI:-0} == 1 ]]; then
    runner+=(--batch)
fi

"${runner[@]}" build "${flags[@]}" \
    //tls:anchors \
    //tls:tls \
    //tls/check:probe \
    //live:live

"${runner[@]}" test "${flags[@]}" \
    --nocache_test_results \
    //tls:tls_test

header=bazel-bin/tls/anchors.h
test -s "$header"

grep -Eq '^#define TAs_NUM[[:space:]]+3$' "$header"
test "$(grep -c 'BR_X509_TA_CA' "$header")" -eq 3
test "$(grep -c 'BR_KEYTYPE_RSA' "$header")" -eq 1
test "$(grep -c 'BR_KEYTYPE_EC' "$header")" -eq 2
test "$(grep -c 'BR_EC_secp384r1' "$header")" -eq 2

printf '%s  %s\n' \
    f3e56830b9017e90bee2639e8acaf7eb3f3681abf85e89ea6db1bdec98e886d4 \
    "$header" | sha256sum -c -

bad=$("${runner[@]}" query --output=label '
  let bins = set(
    //live:live
    //tls/check:probe
    //tls:tls_test_harness
    //tls:tls_test_io_harness
  ) in $bins except attr("axioms", "^\[tls::ffi::https_exchange\]$", $bins)
')

if [[ -n "$bad" ]]; then
    printf 'Unexpected axiom allowlist in\n%s\n' "$bad" >&2
    exit 1
fi

expected=tls/expected.verdict.axioms

test -s "$expected"
test "$(grep -c '^axiom ' "$expected")" -eq 1

grep -Fxq \
    'axiom tls::ffi::https_exchange, of the symbol `https_exchange`' \
    "$expected"

for target in \
    live/live \
    tls/check/probe \
    tls/tls_test_harness \
    tls/tls_test_io_harness
do
    sidecar="bazel-bin/$target.verdict.axioms"
    test -s "$sidecar"
    cmp "$expected" "$sidecar"
    printf 'Verified exact foreign inventory for %s\n' "$target"
done

exe=bazel-bin/live/live
test -x "$exe"
test -s "$exe.verdict"
cmp "$exe" "$exe.verdict"
sha256sum "$exe" "$exe.verdict.axioms"

# These inputs are invalid before the call site. No valid live request
# is included in this test.
python3 -B - <<'PY'
import subprocess

for raw in (
    b"",
    b"\n",
    b"x/y/0\n",
    b"x/y/01\n",
    b"x/y/8",
    b"x/y/8\r\n",
    b"x/y/8\nx",
    b"x/../8\n",
    b"x/y/2147483648\n",
    b"x/y/8\nHTTP/1.1 200 OK\r\n\r\n",
):
    run = subprocess.run(
        ["bazel-bin/live/live"],
        input=raw,
        capture_output=True,
        timeout=5,
        env={},
        check=False,
    )
    if (run.returncode, run.stdout, run.stderr) != (2, b"", b""):
        raise SystemExit(f"unexpected invalid-line result for {raw!r}")
PY
