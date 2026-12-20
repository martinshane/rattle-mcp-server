# Which mistakes did the checker catch?

The default run checks eight intentional changes to classification and rendering. The six-field run adds fourteen changes to JSON projection, date validation and request matching. All twenty-two broke their respective proofs. After each one, the affected target built successfully again with its original sources. These are separate from passing test cases. Run `MUTATIONS=1 bash verify.sh` from a trusted checkout for the default checks, or use the six-field command below for all twenty-two. The [request planner checks](#request-planner-checks) add eighteen more changes, and all eighteen also broke a proof.

The [harness](scripts/mutations.py) requires an initial successful build, a unique source match, the expected failing proof diagnostic and a successful rebuild after restoration. A missing compiler, a wrong source edit or a broken build on its own is not evidence. Each JSON line reports the exit codes and selected diagnostics. The input and output examples here are small enough to compare against the [audit test](test_native.py) and [renderer test](test_render.py).

## Classification and strict input

- **K1 — collapse the two closed outcomes.** Return 3 instead of 2 for `c00`. `decide`, goal `returns-then-state-eq99`, disagreed with the status table.
- **K2 — let a fourth byte change classification.** Force a merged result when the next byte is `0xff`, e.g. `o00` followed by `0xff`. `classify`, goal `returns-then-byte_at-eq255`, failed. This is a library property; the CLIs reject any fourth byte.
- **K3 — admit overlong audit frames.** Replace `!= 3` with `< 3`. Now `c11` plus a newline can succeed. The audit program's `answer`, goal `returns`, failed.
- **K4 — change the code and its specification together.** Map closed without merge to 3 in both. They now agree with one another but the independent [closed_unmerged_case](kernel/proofs/Lib.antt) still requires 2 for `99 ∷ 48 ∷ 48 ∷ xs` for every suffix. Its equality failed to type-check. The accepted-row and arbitrary-tail test proofs failed too.

## Exact tool result

The following all failed `answer` in the [renderer](render/src/main.rt) against its unchanged [response specification](render/specs/Lib.antt):

- **R1** — misspell `closed_unmerged` as `closed_merged`: `returns-then-tag-eq2`.
- **R2** — append a newline to the open result: `returns-then-tag-eq1`. Framing of the outer protocol belongs to the adapter, not the renderer.
- **R3** — swap the open and closed-without-merge branches: `returns-then-tag-eq2` and `returns-then-tag-eq1`.
- **R4** — allow surplus input for the renderer: `returns-then-tag-eq1`, `returns-then-tag-eq2` and `returns-then-tag-eq3`.

## JSON projection checks (optional)

With a local clone as described in the README, run `COILSON_DIR=.local/coilson MUTATIONS=1 bash verify.sh`. The [projection harness](scripts/project_mutations.py) starts from a checked build. It restores and rebuilds the original program after each experiment, then the verification script runs the black-box cases again.

- **P1 — read state from the title.** In `row`, substitute `state(title)` for `state(status)`. A closed, unmerged record titled `open` would yield `o00` instead of `c00`. The checker could not establish `known.state.result ≡ state known.in-Some-b.field-0.now` in `row-returns`.
- **P2 — also change the specification to trust the title.** The description of `row` now matches the bad code. The independent [profile proof](project/proofs/Profile.antt) no longer type-checks against the expected fact packet. The three [original positive examples](project/proofs/Witnesses.antt) and the [reordered packet](project/proofs/Orders.antt) fail as well.
- **P3 — accept extra members.** Replace the exact count check with a minimum of six. All six lookup preconditions and the `fields` return proof fail. An unrelated seventh member could otherwise slip past the six named searches.
- **P4 — reject the last valid byte.** Change `> 65536` to `>= 65536`. The `document` goal `returns-then-len-ge65536` fails. The ten-byte header does not count against the document limit.
- **P5 — route `awesome-8` to the PR 14 check.** The `answer` goal `returns-then-equal_bytes` fails. The selected branch must justify its result for the original input, not just for the JSON that follows the header.
- **P6 — allow PR 8 under `rattle-14` in both code and specification.** Both now agree on the wider rule, but `cross-tree false true` still requires rejection for every supported PR 8 record under that name. Its equality to `none` fails.
- **P7 — replace the line feed after `awesome-8` with a space in both code and specification.** The header length stays the same. The two literal PR 8 successes and the PR 14 refusal under that name fail to type-check because those examples independently require a line feed.
- **P8 — skip a position.** Read index 4 twice instead of reading index 3. The `lookup-returns` proof fails: the six visits no longer implement the specified search.
- **P9 — keep a value after seeing a duplicate.** Make the same change in the code and the accumulator model. `visit-rule`, the singleton case of `keep-summary` and the two-match case of `commute` fail. This checks the search itself: a repeated key in six members also leaves another key missing, which can mask the fault in an end-to-end test.
- **P10 — insist that `number` come first.** Add that restriction to both code and specification. The [permutation proof](project/proofs/Orders.antt) fails at `order-invariant`, and `reordered-packet` can no longer establish `c00` for the literal PR 14 input with its escaped number key last.

### UTC timestamp checks

- **P11 — swap the month digits.** Read the ones digit before the tens digit in `date_part`. The `calendar-date_part` return goal fails against the unchanged [date specification](project/specs/Calendar.antt).
- **P12 — treat every century as a leap year.** Replace the 400-year exception with a 100-year one in both the implementation and specification. The [independent examples](project/proofs/Times.antt) catch the defect twice: `common-1900` fails, and the complete reordered JSON example can no longer justify refusing February 29, 1900.
- **P13 — require 800 years instead of 400.** Change both sides again. February 29, 2000 would now be rejected. The `leap-2000` example, its admission proof and the expected `c11` packet for the raw input all fail.
- **P14 — accept second 60.** Move the exclusive upper bound to 61 in both the code and the specification. The `no-leap-second` witness still requires refusal.

## Linked projector tests

The [native driver](test_project.py) checks 3,580 distinct inputs. Its 360 framing and validation cases include each of 147 documents under both names, damaged headers, alternate number spellings and size boundaries. The projector refuses 251 of these and emits 109 packets. The renderer receives those exact bytes: 49 successful results and 60 contradictory cases rejected.

Another 1,440 inputs cover all 720 key orders for each of two records with opposite merge outcomes. Another 98 exercise reordered objects: two with every key escaped, plus 96 refusals for omissions, unknown names, extra aliases and every way to replace one key with an escaped copy of another. These two groups check projector output directly, not the renderer. The SDK tests also exchange whole files and reverse the key order. Adding a seventh `draft` field distinguishes the two paths: only the reference accepts it.

The remaining 1,682 inputs test merge times under both selectors. They produce 600 packets (including four contradictory triples) and 1,082 refusals. The test constructs Python datetimes from numeric components independently of the checked code. It tries February 29 in every year from 2000 through 2399, month ends, each clock component from 00 through 99, bad punctuation and escaped data. It checks the projector directly. The SDK also swaps the 2000 and 1900 leap-day examples between the two PRs and checks the final tool results.

## Request planner checks

With a local clone of rattle-https-tls as described in the README, run `HTTPS_DIR=.local/https MUTATIONS=1 bash verify.sh`. The [planner harness](scripts/plan_mutations.py) requires a green `//plan:plan`, exactly one match for each edit, the expected failing proof and a green rebuild after the files are restored. All eighteen changes were rejected, and every restore rebuilt.

- **Q1: wrong host.** Write `Host: example.invalid` in the code only. `wire`, goal `returns`, failed against the unchanged request specification.
- **Q2: swap owner and repository.** Call `wire(repo, owner, number)` in `prepare`. `prepare`, goal `returns`, failed.
- **Q3: accept bytes after the line.** Allow one trailing byte. `parse`, goal `returns`, failed.
- **Q4: add an `Authorization` header.** `wire` failed. The HTTPS request crate does not forbid that header; the planner's exact request does.
- **Q5: send POST.** Change the method in the code only. `wire` failed.
- **Q6: change only the specification's path to `/issues/`.** The independent literal witnesses `eight-example` and `fourteen-example` failed. The code-versus-specification check in `wire` fails as well; the build stops at whichever failing check finishes first.
- **Q7: change the path to `/issues/` in both code and specification.** The two agree, but `eight-example` and `fourteen-example` still require the `/pulls/` bytes.
- **Q8: put the number 9 in every request, in both code and specification.** `eight-example` failed where the expected request has `8` and the computed one has `9`. `fourteen-example` failed too.
- **Q9: move the transport origin to `example.invalid` in both code and specification.** `origin-fixed` failed.
- **Q10: allow `_` in owner names.** `owner_byte` failed.
- **Q11: allow 40-byte owners in both code and specification.** The independent `owner-too-long` witness failed.
- **Q12: allow 101-byte repository names.** `repo_ok` failed.
- **Q13: accept `..` as a repository name.** `repo_ok` failed.
- **Q14: accept a leading zero.** Test the first digit against 9 instead of 0. `leading` failed.
- **Q15: reject 2147483647 itself.** `digits`, goal `returns-then-next-ge2147483647`, failed.
- **Q16: return the owner as the number to check, with the request unchanged.** `prepare` failed. The request and the later response check must use the same number.
- **Q17: end the line with CR instead of LF.** `parse` failed at four goals.
- **Q18: send POST in both code and specification.** The literal witnesses failed.

A change made consistently to the code, the specification and the literal witnesses would pass these proofs. The [black-box planner test](test_plan.py) is the remaining check for that case.

## Separate cross-checks

The five native library tests cover the three outcomes, contradictory facts, unknown bytes, short input and suffixes. The audit and renderer programs each have 34 black-box cases checking status, stdout and stderr. The renderer test builds expected results with a separate JSON encoder. `scripts/model.py` independently compares two Python descriptions of the status table over all 16,777,216 triples. There were zero baseline differences, one for a collapsed closed state and 255 when the merged branch ignored timestamp presence. That finite comparison is not a run of the Rattle binary and is not the proof.

The checked executables have no project foreign functions or declared foreign axioms. At the pinned revision an ordinary proved binary without an axiom list produces a `.verdict`, not an empty `.verdict.axioms` file. Staging requires the linked executable to match its nonempty verdict and rejects any axiom sidecar. This does not remove reliance on Rattle's trusted base or on the reviewed contracts.
