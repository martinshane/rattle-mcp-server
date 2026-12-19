#!/usr/bin/env bash
# Stage only the checked consumer plus the public adapter inputs.
set -euo pipefail
cd "$(dirname "$0")/.."
box=${1:?built container ID required}
case ${2:-demo} in
    demo) target=demo; programs=(render) ;;
    profile) target=profile; programs=(render project) ;;
    *) exit 2 ;;
esac
mkdir -p .local
stage=$(mktemp -d .local/stage.XXXXXX)
trap 'rm -rf "$stage"' EXIT
# At the pinned revision a no-FFI, proved target publishes the verdict itself.
# A missing verdict is fatal. A declared axiom sidecar (even empty) is not OK.
docker exec "$box" bash -ec '
    for name in check "$@"; do
        exe=bazel-bin/$name/$name
        test -x "$exe"; test -s "$exe.verdict"; test ! -e "$exe.verdict.axioms"
        cmp "$exe.verdict" "$exe"
        sha256sum "$exe"
    done' bash "${programs[@]}"
for name in "${programs[@]}"; do
    exe=bazel-bin/$name/$name
    docker exec "$box" cat "$exe" > "$stage/pr-$name"
    expected=$(docker exec "$box" sha256sum "$exe.verdict" | cut -d ' ' -f1)
    printf '%s  %s\n' "$expected" "$stage/pr-$name" | shasum -a 256 -c -
done
cp server.py policy.py awesome-8.json rattle-14.json "$stage/"
chmod 755 "$stage" "$stage"/pr-*
chmod 644 "$stage"/*.py "$stage"/*.json
if test -e ".local/$target"; then mv ".local/$target" "$stage.prev"; fi
mv "$stage" ".local/$target"
