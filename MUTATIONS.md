# Which mistakes did the checker catch?

Eight intentional changes, eight proof failures. After each one, the affected target built successfully again with its original sources. These are separate from passing test cases. Run `MUTATIONS=1 bash verify.sh` from a trusted checkout to repeat them inside a disposable container.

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

## Separate cross-checks

The five native library tests cover the three outcomes, contradictory facts, unknown bytes, short input and suffixes. Each linked program has 34 black-box cases checking status, stdout and stderr. The renderer test builds expected results with a separate JSON encoder. `scripts/model.py` independently compares two Python descriptions of the status table over all 16,777,216 triples. There were zero baseline differences, one for a collapsed closed state and 255 when the merged branch ignored timestamp presence. That finite comparison is not a run of the Rattle binary and is not the proof.

The checked executables have no project foreign functions or declared foreign axioms. At the pinned revision an ordinary proved binary without an axiom list produces a `.verdict`, not an empty `.verdict.axioms` file. Staging requires the linked executable to match its nonempty verdict and rejects any axiom sidecar. This does not remove reliance on Rattle's trusted base or on the reviewed contracts.
