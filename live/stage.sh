#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Stage checked native outputs from the disposable Linux build.
# The live sidecar remains beside the conditional live executable.

set -euo pipefail
cd "$(dirname "$0")/.."

box=${1:?built container required}

mkdir -p .local
work=$(mktemp -d .local/live-stage.XXXXXX)
trap 'rm -rf "$work"' EXIT

mkdir "$work/server" "$work/sdk"

docker exec "$box" bash -ec '
    set -euo pipefail

    for target in render/render exchange/offline; do
        exe=bazel-bin/$target
        test -x "$exe"
        test -s "$exe.verdict"
        test ! -e "$exe.verdict.axioms"
        cmp "$exe.verdict" "$exe"
    done

    exe=bazel-bin/live/live
    test -x "$exe"
    test -s "$exe.verdict"
    test -s "$exe.verdict.axioms"
    cmp "$exe.verdict" "$exe"
    cmp tls/expected.verdict.axioms "$exe.verdict.axioms"
'

export_file() {
    local source=$1
    local destination=$2
    local expected

    expected=$(docker exec "$box" sha256sum "$source" | cut -d ' ' -f1)
    docker exec "$box" cat "$source" > "$destination"
    printf '%s  %s\n' "$expected" "$destination" | shasum -a 256 -c -
}

export_file bazel-bin/live/live "$work/server/pr-live"
export_file bazel-bin/live/live.verdict.axioms "$work/server/pr-live.verdict.axioms"
export_file bazel-bin/render/render "$work/server/pr-render"
export_file bazel-bin/exchange/offline "$work/sdk/offline"

cp "$work/server/pr-render" "$work/sdk/pr-render"

for target in server sdk; do
    cp server.py policy.py "$work/$target/"
    chmod 755 "$work/$target"
    chmod 644 "$work/$target"/*.py
done

chmod 755 "$work/server/pr-live" "$work/server/pr-render"
chmod 644 "$work/server/pr-live.verdict.axioms"
chmod 755 "$work/sdk/offline" "$work/sdk/pr-render"

for target in server sdk; do
    if [[ -e .local/$target ]]; then
        mv ".local/$target" "$work.$target.prev"
    fi
    mv "$work/$target" ".local/$target"
done

printf '%s\n' \
    'Production stage: .local/server' \
    'Offline SDK artifacts: .local/sdk'
