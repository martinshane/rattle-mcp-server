# Deliberate defects

A successful proof establishes agreement with a stated contract. Deliberately introducing mistakes tests which requirements the contract and its independent witnesses enforce.

Some controls change both implementation and specification. These test whether independently stated requirements still detect the mistake.

## Evidence requirements

Run the catalog in a disposable build container.

```bash
MUTATIONS=1 bash verify.sh
```

A proof rejection counts only when the original target builds, the intended edit matches its expected location, the relevant proof fails and the restored target builds again.

Syntax errors, unavailable dependencies, timeouts, resource failures and unrelated diagnostics do not count.

The foreign verdict checks, source review guards and Python test failures are reported separately.

## Recorded baseline

| Family | Controls | Recorded result |
|---|---:|---|
| Classification and audit framing | 4 | Four proof rejections |
| Exact tool-result rendering | 4 | Four proof rejections |
| Offline request planner | 18 | Eighteen proof rejections |

These results belong to the recorded classifier, renderer and generalized planner baselines.

## Release candidate

| Family | Controls | Observed result |
|---|---:|---|
| Full-document projection | 27 | 27 proof rejections |
| HTTP exchange | 25 | 25 proof rejections |
| Conditional live proofs | 7 | Seven proof rejections |
| Foreign verdict enforcement | 2 | Two verdict-check failures |
| Source review guards | 5 | Five source-guard rejections |
| Adapter tests | 8 | Eight named test failures |

Recorded December 19, 2026 on the native sources released as v0.1.0, in the pinned toolchain container (linux/amd64 through Rosetta on an Apple Silicon Mac). The 26 baseline controls above were rerun in the same session and were all rejected again.

## Classification and strict input

[Mutation harness](scripts/mutations.py)

| ID | Deliberate defect | Recorded diagnostic |
|---|---|---|
| K1 | Collapse closed without merge into merged | `decide`, `returns-then-state-eq99` |
| K2 | Let a fourth byte change classification | `classify`, `returns-then-byte_at-eq255` |
| K3 | Admit surplus audit input | `answer`, `returns` |
| K4 | Change both code and specification to collapse the closed states | `closed_unmerged_case` equality failed |

K2 exercises the library's arbitrary-suffix property. The executable accepts exactly three input bytes.

K4 exercises an independent witness that preserves the expected classification of closed, unmerged records for every suffix.

## Exact tool result

[Renderer specification](render/specs/Lib.antt)

| ID | Deliberate defect | Recorded diagnostic |
|---|---|---|
| R1 | Misspell `closed_unmerged` | `answer`, `returns-then-tag-eq2` |
| R2 | Append a newline to the open result | `answer`, `returns-then-tag-eq1` |
| R3 | Swap the open and closed-without-merge branches | `answer`, tag 1 and tag 2 goals |
| R4 | Allow surplus renderer input | `answer`, tag 1, 2 and 3 goals |

The [renderer test](test_render.py) also constructs expected MCP objects using an independent JSON encoder.

## Request planner checks

[Planner mutation harness](scripts/plan_mutations.py)

All eighteen recorded planner changes broke proofs. Every restoration rebuilt successfully.

| ID | Deliberate defect | Recorded diagnostic |
|---|---|---|
| Q1 | Write the wrong Host line | `wire`, `returns` |
| Q2 | Swap owner and repository | `prepare`, `returns` |
| Q3 | Accept an extra byte after LF | `parse`, `returns` |
| Q4 | Add an Authorization header | `wire` |
| Q5 | Send POST | `wire` |
| Q6 | Change only the specified path to `/issues/` | `eight-example` and `fourteen-example` |
| Q7 | Change the implementation and specification to `/issues/` | Both literal witnesses |
| Q8 | Hard-code number 9 in implementation and specification | Both literal witnesses |
| Q9 | Change the transport origin in implementation and specification | `origin-fixed` |
| Q10 | Allow underscore in an owner | `owner_byte` |
| Q11 | Allow 40-byte owners in implementation and specification | `owner-too-long` |
| Q12 | Allow 101-byte repository names | `repo_ok` |
| Q13 | Admit `..` as a repository name | `repo_ok` |
| Q14 | Admit a leading zero | `leading` |
| Q15 | Reject the maximum supported number | `digits`, `returns-then-next-ge2147483647` |
| Q16 | Return the owner as the number to check | `prepare` |
| Q17 | End the input line with CR | `parse` |
| Q18 | Send POST in implementation and specification | Both literal witnesses |

The independent planner oracle and the cross-program check provide additional comparisons. The latter passes the same planner line to the planner and projector and verifies both matching and mismatched PR numbers.

## Full-document projection

[Projection mutation harness](scripts/project_mutations.py)

| ID | Deliberate defect | Expected check | Observed diagnostic |
|---|---|---|---|
| P1 | Read state from title | `fields` | Proof rejected at `projection/src/lib.rt:57:1`: unproved goal `returns` |
| P2 | Reinstate an exact six-member requirement | `fields` | Proof rejected at `projection/src/lib.rt:57:1`: unproved goal `returns-then-len-ne6` |
| P3 | Look up merged twice and omit merged_at | `fields` | Proof rejected at `projection/src/lib.rt:57:1`: unproved goal `returns` |
| P4 | Reject a body exactly at the size limit | `document` | Proof rejected at `projection/src/lib.rt:21:1`: unproved goal `returns-then-len-ge1048576` |
| P5 | Replace the requested number with 8 | `dispatch` | Proof rejected at `project/src/main.rt:74:1`: unproved goal `returns` |
| P6 | Keep the first duplicate | `visit` | Proof rejected at `projection/src/lib.rt:71:1`: unproved goal `returns-then-prior` |
| P7 | Keep the first duplicate in code and specification | `keep-summary` | Proof rejected at `projection/proofs/Search.antt:22:29`: computed as far as they go, the two types differ only where one has `none` (expected) and the other has `prior.1` (fo... |
| P8 | Keep the last duplicate | `visit` | Proof rejected at `projection/src/lib.rt:71:1`: unproved goal `returns-then-prior` |
| P9 | Scan every field using the merged key | `scan`, loop invariant | Proof rejected at `projection/src/lib.rt:92:1`: unproved goal `loop-item-preserved` |
| P10 | Swap merge flag and timestamp presence | `assemble` | Proof rejected at `projection/src/lib.rt:244:1`: unproved goal `returns` |
| P11 | Swap both bytes in code and specification | `packet-code` | Proof rejected at `projection/specs/Laws.antt:65:32`: computed as far as they go, the two types differ only where one has `48 ∷ 49 ∷ []` (expected) and the other has `49 ∷... |
| P12 | Use id as the PR number | `fields` | Proof rejected at `projection/src/lib.rt:57:1`: unproved goal `returns` |
| P13 | Ignore mismatched number spelling | `ticket` | Proof rejected at `projection/src/lib.rt:170:1`: unproved goal `returns-in-Number` |
| P14 | Send the complete frame to the document reader | `process` | Proof rejected at `project/src/main.rt:85:1`: unproved goal `returns` |
| P15 | Split the frame on CR | `process` | Proof rejected at `project/src/main.rt:85:1`: unproved goal `returns-in_err-prefix` |
| P16 | Reconstruct the planner line with CR | `header` | Proof rejected at `project/src/main.rt:64:1`: unproved goal `returns` |
| P17 | Reverse the month digits | `calendar-date_part` | Proof rejected at `projection/src/calendar.rt:181:1`: unproved goal `returns` |
| P18 | Admit February 29, 1900 in code and specification | `common-1900` | Proof rejected at `project/proofs/Times.antt:32:15`: as printed, the two types differ only where one has `0` (expected), right after `stamp (Str (bytes "1900-02-29T23:59:... |
| P19 | Refuse February 29, 2000 in code and specification | `leap-2000` | Proof rejected at `project/proofs/Times.antt:28:13`: as printed, the two types differ only where one has `49` (expected), right after `stamp (Str (bytes "2000-02-29T23:59... |
| P20 | Admit second 60 in code and specification | `no-leap-second` | Proof rejected at `project/proofs/Times.antt:104:18`: as printed, the two types differ only where one has `0` (expected), right after `stamp (Str (bytes "2026-01-01T23:59:... |
| P21 | Use title as state in code and specification | `profile-tree` | Proof rejected at `projection/specs/Laws.antt:82:8`: as printed, the two types first differ where one has `by-name n xs` (expected), at the start, and the other has `coll... |
| P22 | Refuse contradictory facts during projection | `assemble` | Proof rejected at `projection/src/lib.rt:244:1`: unproved goal `returns-then-m-a` |
| P23 | Drop explicit first-LF evidence from `Valid` | `explicit-line-guard` | Proof rejected at `project/specs/Lib.antt:35:36`: expected type `Lacks 10 h`, but this has type `Bytes` |
| P24 | Collapse open into closed in code and specification | `state-code true` | Proof rejected at `projection/specs/Laws.antt:58:19`: expected type `state (status-value true) ≡ cond {A = ℕ} true 111 99`, but this has type `state (status-value true) ≡ ... |
| P25 | Admit timestamps longer than 20 bytes in code and specification | `exact-timestamp-width` | Proof rejected at `projection/specs/Laws.antt:41:25`: as printed, the two types differ only where one has `0` (expected), right after `stamp (Str (bytes "2026-01-01T00:00:... |
| P26 | Change April and May month lengths in code and specification | `no-april-thirty-one` | Proof rejected at `project/proofs/Times.antt:56:23`: as printed, the two types differ only where one has `0` (expected), right after `stamp (Str (bytes "2026-04-31T00:00:... |
| P27 | Preserve the first value in the multiplicity specification | `repeated-root` | Proof rejected at `projection/specs/Laws.antt:45:21`: expected type `summary (x ∷ y ∷ []) ≡ (true, none)`, but this has type `summary (x ∷ y ∷ []) ≡ summary (x ∷ y ∷ [])` |

P23 checks the structure of the public specification. The planner grammar independently excludes LF from admitted fields. Removing explicit evidence does not necessarily enlarge the accepted language.

P25 can also break the width preconditions of the subsequent byte-indexing helpers. The independent timestamp witness tests the intended semantic change directly.

### Independent projector tests

[The linked projector tests](test_project.py) cover all 720 arrangements of each of two six-member examples, 98 reordered controls, 1,682 calendar frames, 360 framing and validation cases, additional planner lines, full GitHub responses and equal-byte-width non-ASCII timestamp substitutions.

The six-member cases are a finite test family. The document policy accepts arbitrary additional root members.

The 360 framing and validation cases expect 122 packets and 238 refusals. Of those packets, 62 produce successful tool results and 60 contain contradictory facts that the renderer must refuse.

The timestamp substitution replaces two ASCII month digits with one two-byte UTF-8 character. The timestamp remains exactly 20 bytes long. This exercises the digit checks after the width gate.

## HTTP exchange

[Exchange mutation harness](scripts/exchange_mutations.py)

| ID | Deliberate defect | Expected check | Observed diagnostic |
|---|---|---|---|
| E1 | Treat 404 as unavailable | `failure` | Proof rejected at `exchange/core/src/lib.rt:76:1`: unproved goal `returns-then-code-eq404` |
| E2 | Change the 404 rule in code and specification | `missing-404` | Proof rejected at `exchange/core/specs/Lib.antt:103:15`: expected type `failure 404 [] ≡ Missing`, but this has type `failure 404 [] ≡ failure 404 []` |
| E3 | Recognize 428 instead of 429 | `failure` | Proof rejected at `exchange/core/src/lib.rt:76:1`: unproved goal `returns-then-code-eq428` |
| E4 | Treat every 403 as limited in code and specification | `bare-403` | Proof rejected at `exchange/core/specs/Lib.antt:109:12`: expected type `failure 403 [] ≡ Unavailable`, but this has type `failure 403 [] ≡ failure 403 []` |
| E5 | Project a 301 response | `success` | Proof rejected at `exchange/core/src/lib.rt:58:1`: unproved goal `returns` |
| E6 | Admit 301 in code and specification | `moved-301` | Proof rejected at `exchange/core/specs/Lib.antt:112:13`: expected type `success 301 ≡ false`, but this has type `success 301 ≡ success 301` |
| E7 | Consult the wrong rate-limit header | `rate-add` | Proof rejected at `exchange/core/src/rate.rt:11:1`: unproved goal `returns` |
| E8 | Change the header name in code and specification | `exact-zero` | Proof rejected at `exchange/core/specs/Lib.antt:119:14`: as printed, the two types differ only where one has `Limited` (expected), right after `failure 403 (bytes "X-RateLimi... |
| E9 | Admit duplicate rate evidence | `rate-single` | Proof rejected at `exchange/core/src/rate.rt:68:1`: unproved goal `returns` |
| E10 | Admit duplicate evidence in code and specification | `twice-403` | Proof rejected at `exchange/core/specs/Lib.antt:141:13`: expected type `Limited ≡ Unavailable`, but this has type `Limited ≡ Limited` |
| E11 | Compare the value against `00` | `rate-single` | Proof rejected at `exchange/core/src/rate.rt:68:1`: unproved goal `returns` |
| E12 | Lose trailing whitespace removal | `scan-trim` | Proof rejected at `exchange/core/src/scan.rt:151:1`: unproved goal `returns` |
| E13 | Remove one supported field position | `rate-exhausted` | Proof rejected at `exchange/core/src/rate.rt:83:1`: unproved goal `returns` |
| E14 | Substitute the close-delimited parser | `parse_wire` | Proof rejected at `exchange/core/src/lib.rt:110:1`: unproved goal `returns` |
| E15 | Reject an exact-capacity application response | `interpret` | Proof rejected at `exchange/core/src/lib.rt:136:1`: unproved goal `returns-then-len-ge1179648` |
| E16 | Replace the ticket with 8 | `dispatch` | Proof rejected at `exchange/src/main.rt:84:1`: unproved goal `returns` |
| E17 | Replace the ticket in code and specification | `ticket-fourteen` | Proof rejected at `exchange/specs/Lib.antt:48:19`: computed as far as they go, the two types differ only where one has `49 ∷ 52 ∷ []` (expected) and the other has `56 ∷... |
| E18 | Classify an invalid line as unavailable | `dispatch` | Proof rejected at `exchange/src/main.rt:84:1`: unproved goal `returns-else-prepare` |
| E19 | Split at CR | `process` | Proof rejected at `exchange/src/main.rt:95:1`: unproved goal `returns-else-cut` |
| E20 | Give the HTTP parser the entire input frame | `process` | Proof rejected at `exchange/src/main.rt:95:1`: unproved goal `returns` |
| E21 | Map Limited to exit 5 | `encode` | Proof rejected at `exchange/src/main.rt:107:1`: unproved goal `returns` |
| E22 | Change Limited's exit in code and specification | `selected`, Limited case | Proof rejected at `exchange/proofs/Policy.antt:38:45`: expected type `(encode Limited).0 ≡ 4`, but this has type `(encode Limited).0 ≡ (encode Limited).0` |
| E23 | Project the requested number bytes as the body | `projection-result` | Proof rejected at `exchange/core/proofs/Lib.antt:106:9`: as printed, the two types differ only where one has `known.args.body.now` (expected), right after `ForNumber known.ar... |
| E24 | Treat document rejection as Missing | `packet` | Proof rejected at `exchange/core/src/lib.rt:40:1`: unproved goal `returns` |
| E25 | Admit close-delimited HTTP in code and specification | `no-close-200` | Proof rejected at `exchange/core/specs/Lib.antt:209:16`: expected type `bounded close-only ≡ none`, but this has type `bounded close-only ≡ bounded close-only` |

E14 checks agreement between the executable parser call and the independently stated framing policy. E25 changes both sides. The literal witness still requires refusal of a syntactically valid 200 response with usable JSON and no independent body boundary.

[The exchange tests](test_exchange.py) compare the native program with a Python HTTP and document model using [captured and synthetic fixtures](tests/fixtures/exchange/).

The corpus separately checks fixed-length and chunked success, absent framing, the 100-field limit, informational responses, duplicate framing declarations, truncation, surplus bytes and ambiguous rate-limit evidence.

## Live conditional proofs

[Live mutation harness](scripts/live_mutations.py)

These controls exercise the conditional MIR proofs. They do not verify the C transport.

| ID | Deliberate defect | Expected check | Observed diagnostic |
|---|---|---|---|
| L1 | Replace the prepared request with a different GET | `contact`, local proof | Proof rejected at `live/src/main.rt:81:1`: unproved goal `prove` |
| L2 | Parse a different transport origin | `authorize` | Proof rejected at `live/src/main.rt:48:1`: unproved goal `returns` |
| L3 | Ignore the requested number during interpretation | `evaluate` | Proof rejected at `live/src/main.rt:122:1`: unproved goal `returns` |
| L4 | Reduce the transport buffer by one byte | `contact`, local proof | Proof rejected at `live/src/main.rt:81:1`: unproved goal `prove` |
| L5 | Treat transport failure as Missing | `evaluate` | Proof rejected at `live/src/main.rt:122:1`: unproved goal `returns-else-response` |
| L6 | Map Missing to exit 5 | `encode` | Proof rejected at `live/src/main.rt:139:1`: unproved goal `returns` |
| L7 | Change Missing's exit in code and specification | `selected`, Missing case | Proof rejected at `live/proofs/Policy.antt:68:40`: expected type `(encode Missing).0 ≡ 3`, but this has type `(encode Missing).0 ≡ (encode Missing).0` |

## Foreign verdict enforcement

| ID | Deliberate defect | Expected check | Observed diagnostic |
|---|---|---|---|
| L8 | Remove the declared TLS axiom | Foreign dependency requires an allowlist | Verdict check failed: live calls foreign code, so it needs either foreign `axioms` or `proved = False` |
| L9 | Declare the wrong foreign axiom | Actual foreign contract is not allowed | Verdict check failed: the program takes the contract of `tls::ffi::https_exchange` as an axiom, and no `--axiom` allows that |

The successful build must reproduce the pinned TLS inventory byte for byte.

## Source review controls

These checks exercise the structural review guard separately from the proof checker.

| ID | Deliberate change | Expected check | Observed diagnostic |
|---|---|---|---|
| S1 | Add an early transport call | Qualified call count | Source guard rejected: expected exactly one qualified TLS call |
| S2 | Substitute the request at the call itself | Reviewed argument sequence | Source guard rejected: missing or repeated reviewed operation (`let (count, received) = tls::fetch(` ...) |
| S3 | Replace the reviewed destination reference with an equivalent expression | Reviewed syntax | Source guard rejected: missing or repeated reviewed operation (`let (count, received) = tls::fetch(` ...) |
| S4 | Point the destination at a different origin | Reviewed destination binding | Source guard rejected: missing or repeated reviewed operation `return None;` |
| S5 | Copy the request instead of the received prefix | Reviewed receipt construction | Source guard rejected: missing or repeated reviewed operation `let raw = copy_body(bytes);` |

S3 is a control for the sensitivity of the structural guard. The substituted expression can be semantically equivalent.

The guard checks a specific spelling and ordering of operations. A human must still review the complete call site and its surrounding code.

## Adapter test controls

The following controls require a passing baseline, failure of the designated test after the change and a passing restoration.

| ID | Deliberate defect | Expected test | Observed diagnostic |
|---|---|---|---|
| A1 | Accept Boolean numbers | `test_invalid_never_spawns` | Named adapter test failed; restored test passed |
| A2 | Accept `..` as a repository | `test_invalid_never_spawns` | Named adapter test failed; restored test passed |
| A3 | Inherit the parent environment | `test_environment_and_paths` | Named adapter test failed; restored test passed |
| A4 | Use stdout from a failed process | `test_nonzero_discards_stdout` | Named adapter test failed; restored test passed |
| A5 | Strip surplus renderer whitespace | `test_allowlist` | Named adapter test failed; restored test passed |
| A6 | Always return the newest protocol version | `test_protocol_versions` | Named adapter test failed; restored test passed |
| A7 | Restore the 4,096-request session cutoff | `test_id_window` | Named adapter test failed; restored test passed |
| A8 | Invent request ID zero for uncorrelatable errors | `test_unreadable_id` | Named adapter test failed; restored test passed |

## Separate cross-checks

The native classifier tests cover successful cases, contradictory facts, unknown bytes, short input and arbitrary suffixes.

The audit and renderer programs each have 34 black-box input cases. The renderer test constructs expected results with an independent JSON encoder.

[The finite Python model](scripts/model.py) compares two descriptions of the status table over all 16,777,216 triples. The recorded baseline found zero differences, one difference for a collapsed closed state, and 255 differences when the merged branch ignored timestamp presence.

That finite enumeration checks the Python descriptions. It is separate from the Rattle proofs and linked executable tests.

The executable checks require exact verdict matching. Programs without foreign axioms must have no axiom sidecar. The live binary must have exactly the reviewed TLS sidecar.

Native exit status 1 denotes an I/O failure. A correct output prefix may already have been written. The adapter discards stdout whenever a native child exits unsuccessfully.

None of these experiments establishes correctness of an arbitrary foreign implementation, the build environment, GitHub's responses or the MCP client.
