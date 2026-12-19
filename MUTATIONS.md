# Which mistakes did the checker catch?

The default run checks eight intentional changes to classification and rendering. The six-field run adds seven changes to JSON projection and request matching. All fifteen broke their respective proofs. After each one, the affected target built successfully again with its original sources. These are separate from passing test cases. Run `MUTATIONS=1 bash verify.sh` from a trusted checkout for the default checks, or use the six-field command below for all fifteen.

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

- **P1 — read state from the title.** In `row`, substitute `state(&e.1)` for `state(&b.1)`. A closed, unmerged record titled `open` would yield `o00` instead of `c00`. The checker could not establish `known.state.result ≡ state known.args.b.now.1` in `row-returns`.
- **P2 — also change the specification to trust the title.** The description of `row` now matches the bad code. The independent [profile proof](project/proofs/Profile.antt) no longer type-checks against the expected fact packet. All three [positive examples](project/proofs/Witnesses.antt) fail as well.
- **P3 — accept extra members.** Replace the exact count check with a minimum of six. The `fields` return proof fails. The extra member could be a duplicate in escaped spelling.
- **P4 — reject the last valid byte.** Change `> 65536` to `>= 65536`. The `document` goal `returns-then-len-ge65536` fails. The ten-byte header does not count against the document limit.
- **P5 — route `awesome-8` to the PR 14 check.** The `answer` goal `returns-then-equal_bytes` fails. The selected branch must justify its result for the original input, not just for the JSON that follows the header.
- **P6 — allow PR 8 under `rattle-14` in both code and specification.** Both now agree on the wider rule, but `cross-tree false true` still requires rejection for every supported PR 8 record under that name. Its equality to `none` fails.
- **P7 — replace the line feed after `awesome-8` with a space in both code and specification.** The header length stays the same. The two literal PR 8 successes and the PR 14 refusal under that name fail to type-check because those examples independently require a line feed.

The [native driver](test_project.py) checks 360 distinct inputs. It tries each of the original 147 documents under both names, then checks additional cases including damaged headers, number spellings and size boundaries. The projector refuses 252 inputs and emits 108 packets. The renderer receives those exact bytes: 48 successful results and 60 contradictory cases rejected. These are executions, not universal proofs. The separate SDK tests change just the number, exchange whole files, and check that the strict path never falls back on reordered keys.

## Separate cross-checks

The five native library tests cover the three outcomes, contradictory facts, unknown bytes, short input and suffixes. The audit and renderer programs each have 34 black-box cases checking status, stdout and stderr. The renderer test builds expected results with a separate JSON encoder. `scripts/model.py` independently compares two Python descriptions of the status table over all 16,777,216 triples. There were zero baseline differences, one for a collapsed closed state and 255 when the merged branch ignored timestamp presence. That finite comparison is not a run of the Rattle binary and is not the proof.

The checked executables have no project foreign functions or declared foreign axioms. At the pinned revision an ordinary proved binary without an axiom list produces a `.verdict`, not an empty `.verdict.axioms` file. Staging requires the linked executable to match its nonempty verdict and rejects any axiom sidecar. This does not remove reliance on Rattle's trusted base or on the reviewed contracts.
