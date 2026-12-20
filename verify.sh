#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Verification for local development and GitHub Actions.
# All source changes made by mutation controls stay in the build box.

set -euo pipefail

IMAGE=ghcr.io/martinshane/rattle-toolchain@sha256:31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137
RATTLE_REV=3237c1496bb7566637d2bacf51c67d8c984d4e56
COMPILER_SHA=f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
COILSON_REV=2d7e38c153ea8cd4dddeb8e41cc216ddd5085c11
HTTPS_REV=55aeaec520671e8db30a32089fd739899f76eb2f

inputs=(
    .bazelversion
    MODULE.bazel
    MODULE.bazel.lock
    kernel
    check
    render
    outbound
    plan
    projection
    project
    exchange
    live
    policy.py
    server.py
    test_native.py
    test_render.py
    test_plan.py
    test_project.py
    test_exchange.py
    test_policy.py
    test_wire.py
    test_child.py
    test_isolation.py
    test_profile.py
    tests/make_exchange_fixtures.py
    tests/fixtures
    scripts/verify_coilson.py
    scripts/verify_https.py
    scripts/test_verify_coilson.py
    scripts/mutations.py
    scripts/plan_mutations.py
    scripts/project_mutations.py
    scripts/exchange_mutations.py
    scripts/live_mutations.py
)

destination() {
    case "$1" in
        scripts/*mutations.py) printf '%s\n' "${1#scripts/}" ;;
        *) printf '%s\n' "$1" ;;
    esac
}

build_config() {
    cat "$1/.bazelrc"
    printf '\n%s\n' 'common --lockfile_mode=error'
}

copy_inputs() {
    local source=$1
    local target=$2
    local entry relative

    mkdir -p "$target/scripts" "$target/tests"

    for entry in "${inputs[@]}"; do
        relative=$(destination "$entry")
        cp -R "$source/$entry" "$target/$relative"
    done

    build_config "$source" > "$target/.bazelrc"
}

require_container() {
    test "$PWD" = /opt/site
    test -f /.dockerenv
    test ! -e .git
    test "${RATTLE_HOME:-}" = /opt/rattle/rattle
    test "$(cat /opt/rattle-revision)" = "$RATTLE_REV"
    test -x "$RATTLE_HOME/build/rattle"

    printf '%s  %s\n' \
        "$COMPILER_SHA" "$RATTLE_HOME/build/rattle" |
        sha256sum -c -

    test "$(bazel --version)" = 'bazel 9.3.1'
}

fetch_pin() {
    local repo=$1
    local url=$2
    local revision=$3

    git init --quiet "$repo"

    GIT_TERMINAL_PROMPT=0 git -C "$repo" fetch \
        --quiet --no-tags --depth=1 "$url" "$revision"

    test "$(git -C "$repo" rev-parse --verify FETCH_HEAD)" = "$revision"
    git -C "$repo" cat-file -e "$revision^{commit}"
}

ci_import() {
    test "$PWD" = /opt/site
    test -f /.dockerenv
    test ! -e .git
    test -f /source/MODULE.bazel.lock
    test ! -e MODULE.bazel

    copy_inputs /source /opt/site
    require_container

    mkdir /opt/pins

    fetch_pin /opt/pins/coilson \
        https://github.com/iluebbe/coilson.git "$COILSON_REV"

    fetch_pin /opt/pins/https \
        https://github.com/martinshane/rattle-https-tls.git "$HTTPS_REV"

    python3 -B scripts/verify_coilson.py install /opt/pins/coilson
    python3 -B scripts/verify_https.py install /opt/pins/https

    COILSON_DIR=/opt/pins/coilson \
        python3 -B -m unittest -v scripts.test_verify_coilson
}

native_build() {
    require_container

    local jobs=${JOBS:-1}
    [[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2

    local flags=(--config=recheck "--jobs=$jobs")
    local startup=()

    if [[ ${RATTLE_CI:-0} == 1 ]]; then
        startup=(--batch)
    fi

    bazel "${startup[@]}" build "${flags[@]}" \
        //url:url \
        //url/grammar:url_grammar \
        //request:request \
        //response:response \
        //coilson:coilson \
        //kernel:kernel \
        //check:check \
        //render:render \
        //outbound:outbound \
        //plan:plan \
        //projection:projection \
        //project:project \
        //exchange:exchange \
        //exchange:offline \
        //tls:anchors \
        //tls:tls \
        //tls/check:probe \
        //live:live

    bazel "${startup[@]}" build "${flags[@]}" \
        //url:url_test \
        //request:request_test \
        //response:response_test \
        //coilson:coilson_test \
        //kernel:kernel_test \
        //tls:tls_test

    local base
    base=$(bazel "${startup[@]}" info output_base)

    local bear=("$base"/external/*bearssl/LICENSE.txt)

    if [[ ${#bear[@]} != 1 || ! -s ${bear[0]} ]]; then
        printf '%s\n' 'Cannot locate the pinned BearSSL license.' >&2
        exit 1
    fi

    local library="$RATTLE_HOME/library"
    local notices=(
        "$library/core/src/third_party/memchr/LICENSE-MIT"
        "$library/core/src/third_party/unicode/LICENSE"
        "$library/core/src/third_party/bisection/LICENSE-MIT"
        "$library/std/src/third_party/digits/LICENSE-MIT"
        "$library/std/src/third_party/equivalent/LICENSE-MIT"
        "$library/std/src/third_party/parker/LICENSE-MIT"
        "$library/std/src/third_party/llvm_libc/LICENSE.TXT"
    )

    {
        printf '%s\n\n' 'BearSSL 0.6'
        cat "${bear[0]}"

        for notice in "${notices[@]}"; do
            test -s "$notice"
            printf '\n\n%s\n\n' "${notice#"$library/"}"
            cat "$notice"
        done
    } > THIRD_PARTY

    test -s THIRD_PARTY
}

native_tests() {
    require_container

    local jobs=${JOBS:-1}
    [[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2

    local startup=()
    if [[ ${RATTLE_CI:-0} == 1 ]]; then
        startup=(--batch)
        export HTTPS_DIR=/opt/pins/https
        export COILSON_DIR=/opt/pins/coilson

        python3 -B scripts/verify_coilson.py check "$COILSON_DIR"
        python3 -B scripts/verify_https.py check "$HTTPS_DIR"

        python3 -B -c '
from test_plan import https_runtime_test
if https_runtime_test() is None:
    raise SystemExit("Missing pinned HTTPS runtime test")
'
    fi

    bazel "${startup[@]}" test \
        --config=recheck "--jobs=$jobs" --nocache_test_results \
        //url:url_test \
        //request:request_test \
        //response:response_test \
        //coilson:coilson_test \
        //kernel:kernel_test

    python3 -B tests/make_exchange_fixtures.py --check

    python3 -B -m unittest -v \
        test_native test_render \
        test_plan test_project test_exchange \
        test_policy test_wire test_child test_isolation test_profile

    JOBS="$jobs" bash live/check.sh
    python3 -B plan_mutations.py --cross

    local target exe sidecar

    for target in \
        check/check \
        render/render \
        plan/plan \
        project/project \
        exchange/offline
    do
        exe="bazel-bin/$target"
        sidecar="$exe.verdict.axioms"
        test -x "$exe"
        test -s "$exe.verdict"
        test ! -e "$sidecar"
        test ! -L "$sidecar"
        cmp "$exe.verdict" "$exe"
        sha256sum "$exe"
    done

    exe=bazel-bin/live/live
    test -x "$exe"
    test -s "$exe.verdict"
    test -s "$exe.verdict.axioms"
    cmp "$exe.verdict" "$exe"
    cmp tls/expected.verdict.axioms "$exe.verdict.axioms"

    printf '%s  %s\n' \
        7fffd1071aacd7c01c9168048c3150a74d84ad602545f0f99b3e56c8b6cfc07a \
        "$exe.verdict.axioms" | sha256sum -c -

    sha256sum "$exe" "$exe.verdict.axioms"

    {
        sha256sum server.py policy.py
        sha256sum bazel-bin/live/live |
            sed 's|  bazel-bin/live/live$|  pr-live|'
        sha256sum bazel-bin/live/live.verdict.axioms |
            sed 's|  bazel-bin/live/live.verdict.axioms$|  pr-live.verdict.axioms|'
        sha256sum bazel-bin/render/render |
            sed 's|  bazel-bin/render/render$|  pr-render|'
    } > SHA256SUMS

    test "$(wc -l < SHA256SUMS)" -eq 5
    cat SHA256SUMS

    if [[ -r /sys/fs/cgroup/memory.peak ]]; then
        printf 'Peak container memory in bytes: %s\n' \
            "$(cat /sys/fs/cgroup/memory.peak)"
    fi
}

native_mutations() {
    require_container

    python3 -B mutations.py
    python3 -B plan_mutations.py
    python3 -B project_mutations.py
    python3 -B exchange_mutations.py
    python3 -B live_mutations.py
}

# Internal entry points are invoked from /opt/site.
case "${1:-}" in
    --ci-import)
        ci_import
        exit
        ;;
    --native-build)
        native_build
        exit
        ;;
    --native-tests)
        native_tests
        exit
        ;;
    --native-mutations)
        native_mutations
        exit
        ;;
esac

cd "$(dirname "$0")"

test -s MODULE.bazel.lock
git ls-files --error-unmatch MODULE.bazel.lock >/dev/null
git diff --quiet HEAD -- MODULE.bazel.lock || {
    printf '%s\n' 'Review and commit MODULE.bazel.lock before verification.' >&2
    exit 1
}

mkdir -p .local

ci=0
owned=0
box=
work=$(mktemp -d .local/verify.XXXXXX)

cleanup() {
    if [[ $owned == 1 && -n $box ]]; then
        docker rm -f "$box" >/dev/null || true
    fi
    rm -rf "$work"
}

trap cleanup EXIT

case "${1:-}" in
    --ci)
        test $# == 1
        ci=1
        jobs=1
        image=$IMAGE
        test "${MUTATIONS:-0}" = 0
        ;;
    --prepared)
        test $# == 2
        jobs=${JOBS:-4}
        ;;
    "")
        test $# == 0
        jobs=${JOBS:-4}
        ;;
    *)
        printf 'usage: bash verify.sh [--prepared BOX | --ci]\n' >&2
        exit 2
        ;;
esac

[[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2

if [[ $ci == 0 ]]; then
    python=.venv/bin/python
    test -x "$python"

    image=$("$python" -B -c \
        'from demo import local_image; print(local_image())')

    export COILSON_DIR=${COILSON_DIR:-.collab/coilson}
    export HTTPS_DIR=${HTTPS_DIR:-.collab/https}

    test -d "$COILSON_DIR"
    test -d "$HTTPS_DIR"

    "$python" -B -c '
from test_plan import https_runtime_test
if https_runtime_test() is None:
    raise SystemExit("Missing pinned HTTPS runtime test")
'

    "$python" -B -m unittest -v \
        scripts.test_verify_coilson \
        test_plan.Reference \
        test_policy test_wire test_child test_isolation test_profile

    "$python" -B tests/make_exchange_fixtures.py --check

    copy_inputs "$PWD" "$work/inputs"
fi

if [[ ${1:-} == --prepared ]]; then
    box=$(docker container inspect --format '{{.Id}}' "$2")

    test "$(docker inspect --format '{{.Image}}' "$box")" = \
        "$(docker image inspect --format '{{.Id}}' "$image")"

    test "$(docker inspect \
        --format '{{json .Mounts}} {{.HostConfig.Privileged}} {{.Config.WorkingDir}}' \
        "$box")" = '[] false /opt/site'

    docker exec "$box" bash -ec '
        test ! -e .git
        test -f MODULE.bazel
        test -f render/BUILD.bazel
    '

    # COPYFILE_DISABLE keeps macOS tar from adding AppleDouble ._* entries.
    COPYFILE_DISABLE=1 tar -C "$work/inputs" -cf - . |
        docker exec -i "$box" bash -ec '
            set -euo pipefail
            expected=$(mktemp -d)
            trap "rm -rf \"$expected\"" EXIT
            tar -C "$expected" -xf -
            for item in "$expected"/* "$expected"/.bazel*; do
                diff -r "$item" "./${item##*/}"
            done
        '

    mode=check
else
    options=(
        --platform linux/amd64
        --pull=never
        --workdir /opt/site
    )

    if [[ $ci == 1 ]]; then
        options+=(
            --mount "type=bind,src=$PWD,dst=/source,readonly"
        )
    else
        options+=(--cpus="${CPUS:-4}" --memory="${MEMORY:-20g}")
    fi

    box=$(docker create "${options[@]}" "$image" sleep 43200)
    owned=1
    docker start "$box" >/dev/null

    if [[ $ci == 1 ]]; then
        docker exec "$box" bash /source/verify.sh --ci-import
    else
        docker cp "$work/inputs/." "$box:/opt/site/"
    fi

    mode=install
fi

if [[ $ci == 0 ]]; then
    "$python" -B scripts/verify_coilson.py \
        "$mode" "$COILSON_DIR" docker exec -i "$box"

    "$python" -B scripts/verify_https.py \
        "$mode" "$HTTPS_DIR" docker exec -i "$box"
fi

run_native() {
    docker exec -i \
        --env "JOBS=$jobs" \
        --env "RATTLE_CI=$ci" \
        "$box" bash -s -- "$1" < verify.sh
}

run_native --native-build

# Dependencies are available. Prevent accidental external calls during
# tests, including the invalid-line checks of the real live executable.
if [[ $owned == 1 ]]; then
    docker network disconnect bridge "$box"
fi

run_native --native-tests

if [[ ${MUTATIONS:-0} == 1 ]]; then
    run_native --native-mutations
    run_native --native-build
    run_native --native-tests
fi

if [[ $ci == 0 ]]; then
    "$python" -B scripts/verify_coilson.py \
        check "$COILSON_DIR" docker exec -i "$box"

    "$python" -B scripts/verify_https.py \
        check "$HTTPS_DIR" docker exec -i "$box"
else
    docker exec "$box" python3 -B \
        scripts/verify_coilson.py check /opt/pins/coilson
    docker exec "$box" python3 -B \
        scripts/verify_https.py check /opt/pins/https
fi

for source in MODULE.bazel MODULE.bazel.lock server.py policy.py; do
    docker exec -i "$box" cmp - "$source" < "$source"
done

build_config "$PWD" | docker exec -i "$box" cmp - .bazelrc

bash live/stage.sh "$box"

docker exec "$box" cat SHA256SUMS > "$work/SHA256SUMS"
docker exec "$box" cat THIRD_PARTY > "$work/THIRD_PARTY"
test -s "$work/THIRD_PARTY"

mv "$work/SHA256SUMS" .local/SHA256SUMS
mv "$work/THIRD_PARTY" .local/THIRD_PARTY

(
    cd .local/server
    shasum -a 256 -c ../SHA256SUMS
)

printf '\n%s\n' 'Verified production stage'
cat .local/SHA256SUMS
shasum -a 256 .local/sdk/offline

if [[ $ci == 1 ]]; then
    mkdir -p .local/audit

    for target in check/check plan/plan project/project; do
        name=${target##*/}
        docker exec "$box" cat "bazel-bin/$target" > ".local/audit/$name"
        chmod 755 ".local/audit/$name"

        expected=$(docker exec "$box" sha256sum "bazel-bin/$target" |
            cut -d ' ' -f1)

        printf '%s  %s\n' "$expected" ".local/audit/$name" |
            shasum -a 256 -c -
    done

    (
        cd .local
        shasum -a 256 \
            audit/check audit/plan audit/project sdk/offline \
            server/pr-live server/pr-render \
            server/pr-live.verdict.axioms \
            server/server.py server/policy.py \
            SHA256SUMS THIRD_PARTY > ARTIFACT_SHA256SUMS

        cat ARTIFACT_SHA256SUMS

        tar -czf verified-linux-amd64.tar.gz \
            audit sdk/offline server SHA256SUMS \
            ARTIFACT_SHA256SUMS THIRD_PARTY
    )
else
    "$python" -B demo.py "$image"
    "$python" -B challenges.py "$image"
fi

printf '%s\n' \
    'Native verification and offline checks complete.' \
    'Live GitHub requests require a separate opt-in test.'
