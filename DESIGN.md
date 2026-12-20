# A read-only pull-request status tool

## What is deliberately small

Compare two calls for the same selector with valid sessions, available rate budget and working I/O. Both records must pass validation and agree on number, state, merged flag and merge time. Changing only the title or body should then leave the successful tool content and error flag unchanged. An invalid edit can instead turn that record into an error. This is about a tool result, not the behavior of a language model. The two offline snapshots retain only the PR number, state, merged flag and merge time from the public single-PR endpoint. The two required text fields use an empty title and a null body instead of the public text. Both PRs were closed; only the Awesome Rattle submission had been merged.[7][8][16]

The initial tool is `pr_status(snapshot)`. No repo, URL, arbitrary path, method, shell command, credential, callback, output template or additional argument is accepted. A rejected call cannot access a snapshot through the selector. Only `awesome-8` and `rattle-14` are valid. The server does not fetch or refresh anything. Its launcher mounts only the demo files, read-only, with no external network, no Docker socket and no credentials. One client, one process, sequential calls. These are operational controls, not formal guarantees about the host.

## Protocol profile

Pin MCP 2025-11-25 over UTF-8 newline-delimited JSON-RPC on stdin/stdout. An `initialize` request negotiates that one version; the client signals `notifications/initialized` before discovery or invocation. Only the tools capability is advertised. Ping has an empty result. EOF ends the session. No batch, remote HTTP transport, credentials, resources, prompts or server-initiated requests.[1][2][15]

`tools/list` returns one static schema. `tools/call` returns one text item plus `isError`. Unknown methods/tools and malformed request structures use protocol errors. A disallowed selector or extra tool argument gives `invalid_snapshot`; invalid snapshot data or a contradictory triple gives `unavailable`. An unreadable selected file, a missing or timed-out executable, a nonempty stderr stream, an unexpected exit status or a noncanonical success payload yields a generic internal error (-32603). Valid notifications receive no reply. Invalid frames are drained to the next newline. No raw error details or titles appear in tool content. The caller's own ID is deliberately returned for correlation; the noninterference target does not cover metadata.[3][4][14]

Our restricted profile admits exact integer IDs with absolute value below 2^53 or Unicode string IDs of at most 128 UTF-8 bytes. At most 4,096 distinct request IDs per session. IDs of accepted envelopes may not be reused. Readable out-of-profile IDs are returned on errors but not processed. The tool list has a single page and accepts no cursor. A rolling per-session window permits 12 tool invocations per second, then replies `rate_limited`. Each selector maps to a constant filename. Only that file is opened. Each MCP frame and each selected file has a separate 65,536-byte limit. Python decodes MCP frames and, only in reference mode, snapshot JSON. Its decoder rejects duplicate decoded keys, unpaired surrogates and non-finite numbers, and checks nesting depth (root at zero, depth at most 32). This is a bounded implementation, not full schema validation or conformance. Inputs that exceed a bound may change a result to an error; the intended equality applies only while both inputs remain supported. No timing or resource-independence claim.

## Permissions and verification boundaries

1. In the reference path, Python owns framing, static discovery, schema checks, lookup, JSON decoding, validation of UTC timestamps (`YYYY-MM-DDTHH:MM:SSZ` or null), and normalization. `state` must be exactly `open` or `closed`, the merge bit a Boolean, and the number an exact integer matching the selected snapshot. Free text is discarded. A wrong snapshot or incorrect mapping by this code is outside the native theorem.
2. The pure Rattle library sees the first three bytes only: state `o` or `c`, merge bit `0` or `1`, timestamp presence `0` or `1`. The required table is `o00` → 1, `c00` → 2, `c11` → 3 and everything else → 0. A separate property compares arbitrary tails for the same prefix. This is **not** a proof about raw JSON.
3. The audit and renderer programs require exactly three bytes and EOF. `check` produces one binary tag on success. `render` produces the exact bytes of a successful tool result, not an ID, newline or RPC envelope. Its `rendered_suffix` theorem compares the encoded library classifications before enforcing framing. Each program has a separate `main` contract: invalid input gives status 2 with no output; discard any partial output on I/O failure. The input reader buffers to EOF: do not expose it directly to an untrusted stream. Program guarantees depend on Rattle's trusted base and available resources, not unconditional progress.[17]
4. Only `render` is staged in the reference demo. Python requires exit zero, empty stderr and exact membership in the three approved byte strings. It decodes that result and serializes the outer envelope. This allowlist does not decide whether an approved result matches the input: that depends on the verified renderer and correct staging. The four-second timeout is not an output-volume limit. The adapter captures the child streams in memory and assumes the checked executable has not been replaced. The SDK tests compare decoded results, including error status; they do not prove equivalence of raw messages. The negative control swaps the facts while leaving the misleading text in place.

## Opt-in six-field profile

The `--six-field` switch is fixed by the local launcher, not a tool argument. The staged `profile` directory adds the linked `project` program. Python checks the selector against the allowlist, reads at most 65,537 bytes and rejects an oversized file before launching the child. It does not parse the snapshot. The projector's private stdin format is exactly `awesome-8` or `rattle-14` in ASCII followed by one LF and then the original file bytes through EOF. The ten-byte header is outside the document cap. CRLF is not a valid header terminator; JSON whitespace after the required LF belongs to the document. This framing is internal, not part of MCP.

`Accept` requires the entire input to equal a permitted header concatenated with a document satisfying `Document` for that selector. `unframe` shows there is no alternative split or selector that can justify success. `wrong-number` rules out a result for a supported record under the other name. `malformed` rules out an unrecognized header. On completed, successful I/O a rejected input exits 2 without output. Python translates that rejection to `unavailable`, without fallback. On success it validates the packet alphabet and forwards the same three bytes to `render`. A contradictory packet is refused there. Unexpected child output, timeouts and execution failures are infrastructure errors.

`project` uses the `coilson/` tree at commit `2d7e38c153ea8cd4dddeb8e41cc216ddd5085c11`. Before building, [the importer](scripts/verify_coilson.py) checks the pinned tree ID with Git replacements disabled and compares the container's directory and regular-file paths and file contents with the raw Git objects. A fresh build installs those bytes first; a prepared build only checks them. This assumes a trusted local Git installation and object store, a trusted disposable container and no concurrent edits. It does not authenticate the upstream author or compare filesystem metadata.

We use Coilson's list of ordered, decoded members, never its last-match lookup. Other candidates remain research leads.[11][12][13] No general JSON equivalence claim: the reader contract is relative to Coilson’s `read 128` and `AreUtf8`. The projection requires exactly six members in any order. Escaped spellings of the names are fine; omissions, repeats, unknown keys and nested values are not. The number token is exactly `8` for `awesome-8` or `14` for `rattle-14`, state is `open` or `closed`, merged is a Boolean, and merge time is null or a valid UTC timestamp in the profile below. Title is a string; body is null or a string.

[The order proof](project/proofs/Orders.antt) separates the implementation from its specification. The implementation scans the six members once per required name. Its state distinguishes no match, one match and multiple matches; no later match can undo a duplicate. The specification instead collects every matching value and requires a singleton. `exact-keys` shows that success requires six members and exactly one value for each name. `order-invariant` preserves projection, including refusal, under permutations of the decoded pairs. `wrong-number-orders` extends the number check to every such order.

### Which times count?

[The calendar specification](project/specs/Calendar.antt) checks decoded bytes, not JSON escape spelling. A timestamp has exactly 20 ASCII bytes, `YYYY-MM-DDTHH:MM:SSZ`, on the proleptic Gregorian calendar. Years run from 0001 through 9999; February has 29 days in years divisible by four except centuries not divisible by 400. Hours run from 00 through 23; minutes and seconds from 00 through 59. No offsets, fractions, leap seconds or rollover from `24:00:00`. This validates a date, not whether a merge happened at that time. The reference adapter also checks the hour before calling its ISO parser.

[The native check](project/src/calendar.rt) distinguishes a valid string (ASCII `1` in the packet), null (ASCII `0`) and invalid input (no packet). [The proof](project/proofs/Times.antt) retains the original `raw-independent-orders` examples and generalizes them with `raw-independent-times`. Consider two documents of at most 65,536 bytes each, framed with the same matching selector. Their complete parses must be UTF-8-valid instances of the six-field profile with the same PR number, state and merge flag. The times must both be null or both valid, but need not be equal. Field order, title, body, whitespace and escape spelling may change at the same time. `invalid-time-exact` rules out a packet for an invalid date string in an otherwise supported record. `wrong-time-number-exact` rules out a packet for a mismatched selector regardless of the date value.

For the two valid inputs, the `exact` lemma rules out rejection. Both yield the same packet, even for contradictory facts. The separate renderer rejects the five contradictory packets. The proof does not include faithful forwarding of the original MCP selector, file selection or provenance, the pipe between programs, RPC framing, rate limits or failure reporting. The CLI reads to EOF before checking size; the host must bound input first. On an I/O failure discard partial output.

## Offline request planner

`plan` is a separate checked program that sends nothing. Its input is one line, `owner/repo/number` followed by LF, then EOF. On success it writes the exact HTTP/1.1 request the live client is meant to send, and exits 0:

```text
GET /repos/{owner}/{repo}/pulls/{number} HTTP/1.1
Host: api.github.com
Connection: close
Accept-Encoding: identity
User-Agent: rattle-mcp-server
Accept: application/vnd.github+json
X-GitHub-Api-Version: 2022-11-28
```

Every line ends with CRLF, and an empty line ends the request. The supported names are a documented subset of what GitHub allows. The owner has 1 to 39 ASCII letters, digits and `-`. The repository has 1 to 100 ASCII letters, digits, `.`, `_` and `-`, and is not `.` or `..`. The number is canonical decimal from 1 through 2147483647, with no sign and no leading zero. Anything else exits 2 with no output, including CRLF, trailing bytes, a fourth component, a URL or non-ASCII text.

[The outbound library](outbound/src/lib.rt) builds the request by joining fixed literals and the three validated fields. It does not call the HTTPS request builder. [The grammar proof](outbound/specs/Grammar.antt) states the accepted input independently as `Frame`: the whole line equals owner, `/`, repository, `/`, number and LF, with valid fields. `parse-exact` shows that parsing succeeds exactly on such lines, and `unique` that the split is unique. `bound` shows that any result comes from a valid line and is the literal request for its fields. `refused` and `refusal-exact` show that every other input yields nothing. `no-cr`, `no-lf` and `no-slash` show that accepted fields contain no CR, LF or `/`, so a field cannot add a header line or a path segment. The program's `main` contract restates this against the independent grammar in [its specification](plan/specs/Lib.antt). If a read or write fails, the pinned upstream CLI contract (`Exits` in `rattle/examples/zlib/cli/specs/Filter.antt`) requires status 1 and allows a partial correct prefix, so the caller discards output on any nonzero status.

The library also returns the number exactly as spelled in the request path. The live path is meant to use that same value for the response number check, so the request and the check cannot name different pull requests.

[The witnesses](plan/proofs/Witnesses.antt) pin the planner's result for the two example PRs to literal bytes. They also apply the pinned rattle-https-tls request specification to the corresponding URLs, with this project's header list, and show it computes the same bytes (`https-example`). `origin-fixed` separately pins the transport origin `https://api.github.com/`. The origin and the Host line are each fixed to `api.github.com` by literal witnesses. The HTTPS request crate's header-safety theorem is not reused for arbitrary names; the field exclusions above take its place.

The HTTPS `url` and `request` crates come from martinshane/rattle-https-tls at commit `55aeaec520671e8db30a32089fd739899f76eb2f`. [The importer](scripts/verify_https.py) checks the pinned tree IDs with Git replacements disabled and compares the container's files with the raw Git objects, under the same assumptions as the Coilson importer.

[The planner test](test_plan.py) runs 1,391 distinct inputs through the linked program: 193 are accepted and 1,198 refused, each compared with a Python oracle that uses regular expressions and its own concatenation. The inputs try every byte value in each field position, every one-byte deletion from the two example lines, inserted delimiters, and the length and range boundaries. A host-side check confirms that the two example requests equal the HTTPS client's own runtime-tested requests, apart from the User-Agent value.

This program says nothing about DNS, TLS, whether GitHub answers, redirects or what a live client does with the request.

## Native roadmap

Extra response fields remain out of scope for the six-field reader. General envelope encoding and the session state machine remain separate work. The request shape is now proven separately for every supported owner, repository and number (above). Next come a projection of complete GitHub responses with any extra fields, an offline HTTP response interpreter, and a live program that hands only the planned request to the pinned HTTPS client, with no redirects, no token, bounded responses and stable errors. DNS, certificates, transport and the origin's truthfulness remain distinct assumptions. No general claim of preventing prompt injection or controlling what an agent can do through other tools.

## Sources

[1] https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle — lifecycle
[2] https://modelcontextprotocol.io/specification/2025-11-25/basic/transports — transports
[3] https://modelcontextprotocol.io/specification/2025-11-25/server/tools — tools
[4] https://modelcontextprotocol.io/specification/2025-11-25/basic — basic
[7] https://api.github.com/repos/mikamika06/awesome-rattle/pulls/8 — mikamika06/awesome-rattle/pulls/8
[8] https://api.github.com/repos/anthropics/rattle/pulls/14 — anthropics/rattle/pulls/14
[11] https://raw.githubusercontent.com/iluebbe/coilson/main/README.md — coilson
[12] https://raw.githubusercontent.com/relationalproof/rason/main/README.md — rason
[13] https://raw.githubusercontent.com/KiwiPopLLC/ravel-json/main/README.md — ravel-json
[14] https://www.jsonrpc.org/specification — specification
[15] https://modelcontextprotocol.io/specification/2025-11-25/basic/utilities/ping — ping
[16] https://docs.github.com/en/rest/pulls/pulls — pulls#get-a-pull-request
[17] https://raw.githubusercontent.com/anthropics/rattle/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md — Rattle trust model, pinned
