#!/usr/bin/env bash
# Local Linux/amd64 verification. The build may fetch dependencies; the demo cannot.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .local
python=.venv/bin/python
image=$("$python" -B -c 'from demo import local_image; print(local_image())')
inputs=(.bazelrc .bazelversion MODULE.bazel MODULE.bazel.lock kernel check render test_native.py test_render.py scripts/mutations.py)
# Optional standalone JSON check. Import only the reviewed, pinned upstream tree.
if [[ -n ${COILSON_DIR:-} ]]; then
    inputs+=(project test_project.py scripts/project_mutations.py)
fi
# Optional request planner. Imports only url/ and request/ from the pinned HTTPS commit.
if [[ -n ${HTTPS_DIR:-} ]]; then
    inputs+=(outbound plan test_plan.py scripts/plan_mutations.py)
fi
if [[ $# == 0 ]]; then
    box=$(docker create --platform linux/amd64 --pull=never --cpus=6 --memory=20g "$image" sleep 5400)
    trap 'docker rm -f "$box" >/dev/null' EXIT
    docker start "$box" >/dev/null
elif [[ $# == 2 && $1 == --prepared ]]; then
    # Only for a trusted, disposable build container. No bind mounts or credentials.
    box=$(docker container inspect --format '{{.Id}}' "$2")
    test "$(docker inspect --format '{{.Image}}' "$box")" = "$(docker image inspect --format '{{.Id}}' "$image")"
    test "$(docker inspect --format '{{json .Mounts}} {{.HostConfig.Privileged}} {{.Config.WorkingDir}}' "$box")" = '[] false /opt/site'
    docker exec "$box" bash -ec 'test ! -e .git; test -f MODULE.bazel; test -f render/BUILD.bazel'
    # Don't overwrite a prepared tree. Require matching sources and test drivers.
    for f in "${inputs[@]}"; do
        if test -d "$f"; then
            files=("$f"/BUILD.bazel "$f"/src/*.rt "$f"/proofs/*.antt "$f"/specs/*.antt)
        else
            files=("$f")
        fi
        for src in "${files[@]}"; do
            docker exec -i "$box" cmp - "${src#scripts/}" < "$src"
        done
    done
else
    printf 'usage: bash verify.sh [--prepared disposable-container]\n' >&2
    exit 2
fi
if [[ $# == 0 ]]; then
    for f in "${inputs[@]}"; do docker cp "$f" "$box:/opt/site/"; done
fi
if [[ -n ${COILSON_DIR:-} ]]; then
    "$python" -B -m unittest -v scripts.test_verify_coilson
    mode=check
    if [[ $# == 0 ]]; then mode=install; fi
    "$python" -B scripts/verify_coilson.py "$mode" "$COILSON_DIR" docker exec -i "$box"
fi
if [[ -n ${HTTPS_DIR:-} ]]; then
    mode=check
    if [[ $# == 0 ]]; then mode=install; fi
    "$python" -B scripts/verify_https.py "$mode" "$HTTPS_DIR" docker exec -i "$box"
    "$python" -B -m unittest -v test_plan.Reference
fi
"$python" -B -m unittest -v test_policy test_wire test_child test_isolation test_profile
docker exec "$box" bash -ec '
    test "$(</opt/rattle-revision)" = 3237c1496bb7566637d2bacf51c67d8c984d4e56
    printf "%s  %s\n" f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0 /opt/rattle/rattle/build/rattle | sha256sum -c -
    bazel build --config=recheck --jobs=4 //kernel:kernel //check:check //render:render
    bazel test --config=recheck --jobs=4 --nocache_test_results //kernel:kernel_test
    python3 -B -m unittest -v test_native test_render
'
if [[ ${MUTATIONS:-0} == 1 ]]; then
    docker exec "$box" python3 -B mutations.py
    docker exec "$box" bazel build --config=recheck --jobs=4 //kernel:kernel //check:check //render:render
fi
if [[ -n ${COILSON_DIR:-} ]]; then
    docker exec "$box" bash -ec '
        bazel build --config=recheck --jobs=4 //project:project
        bazel test --config=recheck --jobs=4 --nocache_test_results //coilson:coilson_test
        exe=bazel-bin/project/project
        test -x "$exe"; test -s "$exe.verdict"; test ! -e "$exe.verdict.axioms"
        cmp "$exe.verdict" "$exe"
        sha256sum "$exe"
        python3 -B -m unittest -v test_project
    '
    if [[ ${MUTATIONS:-0} == 1 ]]; then
        docker exec "$box" python3 -B project_mutations.py
        docker exec "$box" python3 -B -m unittest -v test_project
    fi
    bash scripts/stage.sh "$box" profile
    "$python" -B profile_demo.py
fi
if [[ -n ${HTTPS_DIR:-} ]]; then
    docker exec "$box" bash -ec '
        bazel build --config=recheck --jobs=4 //plan:plan
        exe=bazel-bin/plan/plan
        test -x "$exe"; test -s "$exe.verdict"; test ! -e "$exe.verdict.axioms"
        cmp "$exe.verdict" "$exe"
        sha256sum "$exe"
        python3 -B -m unittest -v test_plan
    '
    if [[ ${MUTATIONS:-0} == 1 ]]; then
        docker exec "$box" python3 -B plan_mutations.py
        docker exec "$box" python3 -B -m unittest -v test_plan
    fi
fi
bash scripts/stage.sh "$box"
"$python" -B demo.py "$image"
"$python" -B challenges.py "$image"
