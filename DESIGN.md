# Rattle MCP Server design

## Scope

The server exposes one read-only MCP tool for public GitHub pull requests. It accepts repository coordinates, performs a bounded HTTPS lookup and returns a fixed status or error.

A successful answer contains no text obtained from the pull request.

The native programs are separated so that the request policy, document policy, HTTP policy and result vocabulary can each be checked in an executable without foreign functions.

## Data flow

```text
MCP client
    |
    | JSON-RPC over stdio
    v
server.py
    |
    | owner/repo/number + LF
    v
pr-live
    |
    +-- outbound::prepare
    +-- outbound::origin
    +-- tls::fetch
    +-- exchange::interpret
    |       +-- response::parse_closed
    |       +-- projection::document
    |               +-- coilson::read
    |
    | exactly three bytes on success
    v
pr-render
    |
    | one literal MCP result
    v
server.py
    |
    | JSON-RPC response
    v
MCP client
```

Python validates the MCP arguments and constructs the input line. The native planner validates the complete line again. Python never supplies a separate expected number or parses the GitHub response on the production path.

The Python document model in [policy.py](policy.py) exists for independent tests.

## MCP adapter

[server.py](server.py) implements a restricted MCP stdio session for `2025-11-25` and `2025-06-18`.

A supported requested version is echoed. Other versions receive the latest supported version, `2025-11-25`. The client decides whether it can continue.

The two supported versions share the tool discovery and call shapes used here, the read-only and open-world annotations, text content and `isError`. The server offers no structured output schema, task support or batching.

The March 2025 protocol's batching requirements and the different November 2024 tool metadata are outside this profile.

The supported operations are initialization, initialized notification, ping, tool discovery and `pr_status`. The tool advertises read-only and open-world behavior.

The adapter reads one UTF-8 JSON value per line. It rejects duplicate decoded object names, non-finite numbers, invalid Unicode, excessive nesting and messages larger than 65,536 bytes excluding LF.

Supported IDs are integers with absolute value below 2^53 or strings of at most 128 UTF-8 bytes. Clients must keep IDs unique throughout a session.

The adapter uses a FIFO queue and set to remember the latest 4,096 distinct IDs. It rejects duplicates still in that history. Eviction prevents the history limit from terminating a long-running session. It also means that the server cannot detect every historical duplicate.

A readable string or integer ID is preserved in an error response. An error without a determinable ID carries JSON null, following JSON-RPC 2.0 section 5. Valid notifications receive no reply.

The November 2025 MCP error schema permits an omitted ID in malformed-request cases. The official Python SDK's typed error model requires a string or integer. The null-ID behavior is consequently covered by raw-wire tests and is a limitation of malformed-message interoperability.

Valid tool arguments contain exactly `owner`, `repo` and `number`. In particular a Boolean cannot serve as an integer argument.

The adapter starts native children using absolute paths and an empty environment. The live deadline is 25 seconds. The renderer deadline is four seconds.

A failed live process contributes no usable stdout. On success the adapter checks the three-byte packet's shape and passes the original bytes to the renderer. It accepts only the exact three permitted successful result encodings.

The adapter decodes that result and serializes the surrounding JSON-RPC message. This final serialization remains trusted.

### Rate limits

A valid attempted lookup consumes one position in each of two rolling windows. The session allows eight calls per minute and 48 per hour.

Malformed arguments do not consume a lookup. Transport and application failures do consume one.

These counters belong to an individual server process. They cannot establish a global limit across different processes or machines sharing an IP address.

## Offline request planner

`plan` is a separate checked program that sends nothing. Its input is one line, `owner/repo/number` followed by LF, then EOF. On success it writes the exact HTTP/1.1 request and exits 0.

```text
GET /repos/{owner}/{repo}/pulls/{number} HTTP/1.1
Host: api.github.com
Connection: close
Accept-Encoding: identity
User-Agent: rattle-mcp-server
Accept: application/vnd.github+json
X-GitHub-Api-Version: 2022-11-28
```

Every line ends with CRLF, and an empty line ends the request.

The supported names are a documented subset of what GitHub allows. The owner has 1 to 39 ASCII letters, digits and `-`. The repository has 1 to 100 ASCII letters, digits, `.`, `_` and `-`, excluding `.` and `..`. The number is canonical decimal from 1 through 2147483647, with no sign and no leading zero.

Anything else exits 2 with no output, including CRLF, trailing bytes, a fourth component, a URL or non-ASCII text.

[The outbound library](outbound/src/lib.rt) builds the request by joining fixed literals and the three validated fields. It does not call the HTTPS request builder.

[The grammar proof](outbound/specs/Grammar.antt) states the accepted input independently as `Frame`. The whole line equals owner, `/`, repository, `/`, number and LF, with valid fields.

- `parse-exact` shows that parsing succeeds exactly on such lines.
- `unique` shows that the split is unique.
- `bound` shows that any result comes from a valid line and is the literal request for its fields.
- `refused` and `refusal-exact` show that every other input yields nothing.
- `no-cr`, `no-lf` and `no-slash` show that accepted fields cannot add a header line or a path segment.

The program's `main` contract restates this against the independent grammar in [its specification](plan/specs/Lib.antt).

If a read or write fails, the pinned upstream CLI contract requires status 1 and permits a partial correct output prefix. The caller discards output on every nonzero status.

The library also returns the number exactly as spelled in the request path. The live source retains that value for the response number check.

[The witnesses](plan/proofs/Witnesses.antt) pin the planner's result for the two example PRs to literal bytes. They also apply the pinned HTTPS request specification to the corresponding URLs, with this project's header list, and show it computes the same bytes in `https-example`.

`origin-fixed` separately pins the transport origin `https://api.github.com/`. The origin and the Host line are each fixed to `api.github.com` by literal witnesses. The HTTPS request crate's header-safety theorem is used only for comparison on the examples. The arbitrary-input argument relies on the planner's own grammar, literal request specification and field exclusions.

The HTTPS `url` and `request` crates come from martinshane/rattle-https-tls at commit `55aeaec520671e8db30a32089fd739899f76eb2f`. [The importer](scripts/verify_https.py) checks the pinned tree IDs with Git replacements disabled and compares the container's files with raw Git objects.

[The planner test](test_plan.py) exercises 1,391 inputs through the linked program. Its independent Python oracle accepts 193 and refuses 1,198. The inputs try every byte value in each field position, every one-byte deletion from the two example lines, inserted delimiters, and the length and range boundaries.

A separate comparison checks that the two example requests equal the HTTPS client's own runtime-tested requests after accounting for the different User-Agent.

The planner alone says nothing about DNS, TLS, whether GitHub answers or what a foreign transport does with the request.

## JSON projection

[The projection library](projection/src/lib.rt) receives the requested decimal number bytes and a raw response body.

The document limit is 1,048,576 bytes. Coilson reads a complete JSON document with a maximum nesting depth of 128. Its object representation preserves member order and duplicate names. Numbers retain their original spelling.

The projector examines only root object members using their decoded names.

| Root member | Required value |
|---|---|
| `number` | One JSON number with exactly the requested decimal spelling |
| `state` | One string equal to `open` or `closed` |
| `merged` | One Boolean |
| `merged_at` | One null or one accepted UTC string |

Each of these four names must occur exactly once. For example, `state` and `st\u0061te` together cause refusal. An unrelated duplicate name does not affect projection. Nested values cannot satisfy a missing root field.

The independent specification uses the list of values associated with each decoded name. A single occurrence must give a singleton list. The implementation tracks whether a value has already been observed, so a later match cannot silently replace the first one.

See the [search proof](projection/proofs/Search.antt) and [projection laws](projection/specs/Laws.antt).

### Calendar

A non-null merge timestamp must decode to exactly 20 ASCII bytes in the form `YYYY-MM-DDTHH:MM:SSZ`.

The accepted years are 0001 through 9999. The calendar uses Gregorian month lengths and the usual divisible-by-four, century and 400-year leap rules.

Hours range from 00 to 23. Minutes and seconds range from 00 to 59. The reader rejects fractions, offsets, leap seconds, lowercase separators, bad padding and impossible dates.

See the [calendar specification](projection/specs/Calendar.antt) and [independent calendar witnesses](project/proofs/Times.antt).

### Independence and number binding

The offline [projector](project/src/main.rt) accepts a planner line followed by the unchanged document bytes through EOF.

The [profile proof](project/proofs/Profile.antt) relates the whole input to the selected number and the document specification.

The [order and independence proof](project/proofs/Orders.antt) establishes `raw-independent-times` for two independently read documents.

Both documents must meet the size, parsing and profile conditions. The validated request lines must provide the same number spelling. The state, merge flag and timestamp presence must agree.

Under those conditions their correct projection results agree. Their unrelated members, field order and valid timestamp values may differ.

`missing-or-multiple`, `missing-root`, `duplicate-root`, `wrong-number-exact` and `invalid-time-exact` separately establish refusal conditions.

The proof permits different owners and repositories when the requested number agrees. It does not establish response repository identity.

### Packet representation

The first byte is `o` or `c`. The second is `0` or `1` for the merge flag. The third is `0` or `1` for timestamp presence.

All eight combinations are representable. Projection preserves contradictory combinations so the classifier remains responsible for deciding whether the facts form a supported verdict.

## HTTP interpretation

[The exchange library](exchange/core/src/lib.rt) interprets a validated number and a complete HTTP/1.1 application byte sequence.

The input limit is 1,179,648 bytes. The library calls the pinned `response::parse` implementation through `parse_wire`. Its contract uses `self_framed`, which is exactly `parse false`.

The supported response profile permits up to eight informational responses, 16,384 total response-head bytes, 100 fields per head and 1,048,576 decoded body bytes.

An ordinary response requires exact Content-Length or supported chunked framing. Chunked input permits up to 4,096 positive-size chunks and requires an empty trailer section. A response without an independent boundary is refused even if its bytes form a complete JSON document.

The parser handles bodyless 204 and 304 responses under their HTTP-specific rules. Neither status can produce a successful packet.

The parser refuses ambiguous lengths, conflicting transfer framing, malformed CRLF boundaries, unsupported transfer coding and incomplete framed bodies.

The `framing-safe` theorem applies the HTTPS crate's independent `parse_safe` theorem with closure disabled. The `no-close-200` and `fixed-200` witnesses compare the same JSON body under absent framing and an exact Content-Length. The first is refused and the second exposes the expected body.

This establishes framing relative to the supplied bytes. Authentication, completeness of the actual network exchange and response provenance remain transport responsibilities.

### Status policy

| Condition after successful framing | Outcome |
|---|---|
| 200 and accepted document | Packet |
| 200 and refused document | Unavailable |
| 404 | Missing |
| 429 | Limited |
| 403 with unique exhausted rate-limit evidence | Limited |
| Other 403 | Unavailable |
| Any other status, including redirects | Unavailable |

A framing failure or application size violation is always Unavailable for a valid request.

The 403 evidence consists of exactly one final-head field whose name equals `X-RateLimit-Remaining` under ASCII case folding. After trimming surrounding spaces and horizontal tabs, its entire value must equal the single byte `0`.

Two occurrences, `00`, `0, 1` and an absent field all fail that condition.

The [HTTP laws](exchange/core/specs/Laws.antt) establish the status table, header evidence condition and connection between a 200 response and the document relation.

The header independence property applies after framing succeeds. A change to unrelated bytes that breaks framing can still cause an error.

### Offline executable

[The offline exchange program](exchange/src/main.rt) accepts a planner line followed by captured HTTP application bytes.

| Exit | Stdout | Meaning |
|---:|---|---|
| 0 | Three bytes | Projected facts |
| 1 | Possibly a partial prefix | I/O failure |
| 2 | Empty | Invalid planner input |
| 3 | Empty | Missing |
| 4 | Empty | Limited |
| 5 | Empty | Unavailable |

An invalid planner line takes priority over the response. The response cannot repair an invalid line.

The upstream CLI `Exits` contract permits status 1 when a read or write fails. `OnCourse` permits empty output or a prefix of a correct output following a complete read. The adapter discards stdout for every nonzero status. The other ordinary error exits require empty output.

## Classification and rendering

[The kernel](kernel/src/lib.rt) classifies the first three bytes of a byte slice. Its suffix theorem covers arbitrary additional bytes. Short or unknown prefixes are invalid.

The executable input is stricter. Both the audit program and renderer require exactly three bytes followed by EOF.

| Packet | Audit byte | Success text |
|---|---:|---|
| `o00` | 1 | `open` |
| `c00` | 2 | `closed_unmerged` |
| `c11` | 3 | `merged` |

The audit byte is binary. The renderer instead writes the exact compact JSON object from its [literal specification](render/specs/Lib.antt), with no newline or request ID.

All other packets are refused. The adapter converts renderer refusal to `unavailable`.

The renderer proves equality to specified bytes. The meaning of those literal bytes as MCP JSON is reviewed and independently tested.

## Live transport

The [live source](live/src/main.rt) contains one syntactic call to `tls::fetch`.

`authorize` calls `outbound::prepare`, obtains the fixed origin and retains the request bytes and borrowed number. A failed authorization returns before the call.

`contact` constructs the request slice and destination reference. A local proof checks their relationship to the validated input and the buffer length immediately before the call.

The response buffer contains 1,179,648 bytes. A successful return exposes a prefix of the final buffer. The source copies exactly that prefix into the receipt.

`evaluate` interprets the receipt using the retained number. A missing transport response yields Unavailable. `encode` implements the same status vocabulary as the offline exchange.

The [live specification](live/specs/Lib.antt) and [policy theorems](live/proofs/Policy.antt) connect authorization, receipt interpretation, error classes and packet output.

### Exact scope of the conditional verdict

The live binary declares one foreign axiom, `tls::ffi::https_exchange`.

Its foreign contract requires a nonempty host of at most 253 bytes and a positive port. It preserves the output buffer length and bounds the signed result between -13 and the original buffer length.

The contract leaves the actual response bytes arbitrary. It does not establish that any request was transmitted, identify a remote peer, establish authenticated closure or connect the response bytes to GitHub.

The source-level authorization proof establishes the values of the locals at the call boundary. The reviewed source supplies those locals as arguments.

The ordinary Rattle I/O trace does not provide an observable history of arbitrary foreign calls. Call ordering, argument placement and call count therefore also receive source review and structural mutation checks.

The live result relation contains a receipt witness. A successful result must correspond to a bounded, accepted HTTP response and an accepted document under the requested number. The relation does not prove where the receipt originated.

**No theorem covers the linked live executable.**

The foreign verdict applies at the MIR level, conditional on the declared axiom. The trusted base additionally includes the backend's foreign-code handling, linker, C code, BearSSL, libc and other linked components.

A false foreign axiom can invalidate all conditional guarantees.

### Transport policy

The transport uses TLS 1.2, hostname checking and three compiled trust anchors.

- ISRG Root X1
- ISRG Root X2
- USERTrust ECC Certification Authority

There is no system trust-store fallback or runtime anchor selection. The certificate verifier has a restricted profile and does not perform revocation checking.

The C transport uses synchronous DNS resolution and a nominal 20-second exchange deadline. DNS can exceed that deadline. The adapter applies its own process timeout.

The C implementation requires a clean TLS exchange and rejects bare TCP EOF or incomplete transmission. Its closure handling remains part of the trusted transport policy.

The checked HTTP interpreter independently requires supported framing on the supplied bytes. None of its acceptance rules uses the successful transport return as evidence of a close-delimited body boundary.

The fixed request path identifies the intended repository and pull request. The JSON projector checks the pull request number. Repository identity still relies on the request and trusted exchange.

See the pinned [transport trust document](https://github.com/martinshane/rattle-https-tls/blob/55aeaec520671e8db30a32089fd739899f76eb2f/TRUST.md).

## Build inputs and distribution

The build uses the following revisions.

| Component | Revision |
|---|---|
| Rattle | `3237c1496bb7566637d2bacf51c67d8c984d4e56` |
| Coilson | `2d7e38c153ea8cd4dddeb8e41cc216ddd5085c11` |
| Rattle HTTPS & TLS | `55aeaec520671e8db30a32089fd739899f76eb2f` |
| Bazel | `9.3.1` |
| Rust toolchain | `nightly/2026-08-15` |
| BearSSL | `0.6` |

[The root module](MODULE.bazel) pins the foreign toolchain, BearSSL archive and trust-anchor inputs. The tracked lockfile must be reviewed whenever dependency resolution changes.

The importers use raw pinned Git objects for [Coilson](scripts/verify_coilson.py) and [HTTPS dependencies](scripts/verify_https.py).

The toolchain image is pinned to `ghcr.io/martinshane/rattle-toolchain@sha256:31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137`. The local Rattle module override resolves inside that image.

The [verification script](verify.sh) checks the Rattle revision and compiler SHA-256 `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0`.

`--config=recheck` sets `--define=checked=off`. Rattle runs the normal proof actions for the logic and library instead of substituting a trusted prechecked pack. This configuration retains ordinary Bazel action caching.

The script compares native executables with their verdict files and checks the live sidecar against the pinned TLS inventory. The expected inventory SHA-256 is `7fffd1071aacd7c01c9168048c3150a74d84ad602545f0f99b3e56c8b6cfc07a`.

The [runtime image](Dockerfile) packages the verified production executables together with the adapter, Python runtime, required libraries, notices, manifest and live axiom inventory.

The image runs as an unprivileged numeric user. It requires DNS and outbound HTTPS. It requires no host volume, Docker socket, credentials or writable application directory.

The check workflow retains a tested image archive and a record of its archive SHA-256, Docker image ID, Git commit and check-run identity for seven days. Release promotion selects a successful check of the tagged commit and verifies the record, archive, image ID, version and revision label before pushing the image. The release job does not compile source or assemble a replacement image.

Artifact hashes establish which bytes a particular build produced. They do not by themselves establish reproducible builds, trustworthy source or trustworthy build infrastructure. The workflow, GitHub Actions service, runner, artifact storage and registry remain trusted.

The release workflow's run summary links the check run that built and tested the published image.

## Evidence and limits

[The mutation catalog](MUTATIONS.md) separates proof failures, foreign verdict enforcement, source checks and adapter test failures.

The native black-box tests exercise independent models and captured public responses. The SDK integration uses an offline fixture transport and the checked exchange executable. A separate opt-in smoke test exercises the live transport.

The official MCP Python SDK is a test dependency. The runtime adapter uses Python's standard library.

The project makes no general claim about prompt injection resistance, arbitrary MCP implementations, GitHub's truthfulness or how an AI model uses the returned status.

Rattle's [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md) documents resource exhaustion, machine assumptions, trusted components and known verification limitations.
