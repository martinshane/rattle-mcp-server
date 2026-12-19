#!/usr/bin/env bash
# Stage only the checked consumer plus the public adapter inputs.
set -euo pipefail
cd "$(dirname "$0")/.."
box=${1:?built container ID required}
mkdir -p .local
stage=$(mktemp -d .local/stage.XXXXXX)
trap 'rm -rf "$stage"' EXIT
# At the pinned revision a no-FFI, proved target publishes the verdict itself.
# A missing verdict is fatal. A declared axiom sidecar (even empty) is not OK.
docker exec "$box" bash -ec '
    for name in check render; do
        exe=bazel-bin/$name/$name
        test -x "$exe"; test -s "$exe.verdict"; test ! -e "$exe.verdict.axioms"
        cmp "$exe.verdict" "$exe"
        sha256sum "$exe"
    done'
docker exec "$box" bash -ec 'cat bazel-bin/render/render' > "$stage/pr-render"
expected=$(docker exec "$box" sha256sum bazel-bin/render/render.verdict | cut -d ' ' -f1)
printf '%s  %s\n' "$expected" "$stage/pr-render" | shasum -a 256 -c -
cp server.py policy.py awesome-8.json rattle-14.json "$stage/"
chmod 755 "$stage" "$stage/pr-render"
chmod 644 "$stage"/*.py "$stage"/*.json
if test -e .local/demo; then mv .local/demo "$stage.prev"; fi
mv "$stage" .local/demo
