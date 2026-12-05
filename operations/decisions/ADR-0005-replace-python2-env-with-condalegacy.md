# ADR-0005 — Replace the Python 2 env with `condaLegacy` (Python 3.6), versions held except Ragout

- **Status:** accepted
- **Date:** 2026-11-29
- **Issue:** #17 (design agreed in a maintainer grill session, 2026-11-29)

## Context

`install.sh` builds a second conda env, `src/conda2`, on **Python 2.7.18** (end of life). It
provides more than Ragout:

| Tool | Version | Used by |
|---|---|---|
| ragout | 2.2 | assembly stage 3 (scaffolding) |
| mummer (nucmer, show-coords) | 3.23 | stage 3, via `scaffold_builder.py` |
| bcftools | 1.11 | `bcftools consensus`, assembly stages 4 and 6 (builds the consensus genome) |
| lofreq | 2.1.3.1 | SNP-calling module |
| python2 | 2.7.18 | runs `scaffold_builder.py` (third-party, Python 2) |

Bioconda metadata (checked 2026-11-29): bcftools 1.11 and mummer 3.23 don't depend on Python, so
they install on any env unchanged. lofreq 2.1.3.1 has Python builds only up to **3.6** (2.1.4 adds
3.7). Ragout 2.2 is Python 2-only; **2.3** has builds for 3.6, 3.7 and 3.8. So the only
**unavoidable** version change is Ragout 2.2 → 2.3. The base env is Python 3.7 with pinned packages
(ADR-0001); adding packages to it risks an unsolvable env, which is why SPAdes got its own env
(ADR-0002). `toolpath.py` puts `src/conda2/bin` on `PATH` (#33), which Ragout relies on to find its
helper programs by bare name.

## Decision

1. **Change only what's forced, in two steps.** Step 1 (#17) moves everything off Python 2 while
   **keeping every tool version** except the forced **Ragout 2.2 → 2.3**. Upgrading tool versions and
   Python is a separate, later issue (step 2).
2. **One dedicated Python 3.6 env, `src/condaLegacy`**, replaces `conda2` one-for-one: ragout 2.3,
   mummer 3.23, bcftools 1.11, lofreq 2.1.3.1. The base env is untouched. Python 3.6 is accepted
   for step 1 although it is itself end of life; step 2 moves to a supported Python.
3. **Installed like `condaSpades`**, by the base conda with exact pins:
   `conda create -p ./src/condaLegacy -c conda-forge -c bioconda -y python=3.6 ragout=2.3 mummer=3.23 bcftools=1.11 lofreq=2.1.3.1`.
   The Miniconda2 download is removed from `install.sh`. **If the pins don't solve, stop and ask;
   don't loosen them.** On machines that already have `src/conda2`, it is **left in place** (unused,
   gitignored); the README says it can be deleted.
4. **Repointing:** the command runner's tool table moves the ex-`conda2` tools to `condaLegacy` and
   drops the `python2` entry; `toolpath.py` puts `src/condaLegacy/bin` on `PATH` instead of
   `src/conda2/bin`.
5. **`scaffold_builder.py` is ported faithfully to Python 3**, keeping Python 2 semantics explicitly
   (`//` where Python 2 floored, `str.maketrans`, and Python 2 iteration order if the comparison shows
   it matters). It runs on the **base env's `python3`** (it needs only the standard library) and uses
   the command runner, replacing the special-case exit checks from #42.
6. **Proof of faithfulness, before anything is deleted:**
   - the port: the Python 2 original and the Python 3 port, run on real stage-3 inputs from both
     goldens, must produce **byte-identical** outputs;
   - the tools: `tests/harness/compare_legacy_env.sh` runs each moved tool from `conda2` and from
     `condaLegacy` on the same real smoke-run inputs (lofreq `call-parallel`, bcftools `consensus`,
     nucmer/show-coords, ragout); outputs must be identical, ignoring command/date header lines. This
     is lofreq's only check, since SNP calling has no golden.
7. **Acceptance for the goldens:** both identical means done. If either changes (expected only
   from Ragout 2.3), first confirm via stage 3's `finalScaffold.fasta` that Ragout is the cause, then:
   - **Merlin golden:** still **0 substitutions and 0 indels** vs the Merlin reference; length within
     ±0.1% of 235,645 bp;
   - **merlinVar golden:** the **exact same SNP set** vs Merlin from `nucmer` + `show-snps -C`
     (positions in **repeat regions**, which `-C` excludes as ambiguously aligned, may differ; see the
     ARCHITECTURE.md glossary).

   Meeting the bar: new fingerprints are proposed in the PR and approved by the maintainer by
   merging. Missing it: stop and report; nothing is re-approved.
8. **Delivery as two PRs:** (1) the `scaffold_builder.py` port alone, with its tools still from
   `conda2`, so both goldens must pass unchanged; (2) the env swap: create `condaLegacy`, run the
   comparison script, repoint the runner and `PATH`, update `install.sh` and the verify scripts, and
   check the goldens against decision 7.

## Why

- **(1) Hold versions:** #17's purpose is removing end-of-life Python 2, not upgrading tools.
  Holding versions keeps the consensus step (bcftools) unable to change for version reasons, and
  leaves Ragout as the only explanation for any golden change.
- **(2) Dedicated env over the base env:** the base env's pins have broken before (ADR-0001/0002);
  lofreq 2.1.3.1 can't install on 3.7 anyway; a one-for-one replacement is one table swap and easy
  to roll back. **Over splitting** C tools into the base env: that touches the pinned env and makes
  one swap two.
- **(3) Leave `conda2` on disk:** deleting users' directories automatically is wrong, and keeping it
  is what makes the decision-6 comparison possible.
- **(5) Base `python3` for the port:** it needs no third-party packages, and on the base env it can
  use the runner like every other helper.
- **(6)/(8) Separate proofs and PRs:** a golden change must be attributable either to our port or to
  Ragout, never ambiguous.
- **(7) Bar agreed in advance**, so a change isn't judged after the fact. "Same SNP set outside
  repeat regions" is stricter than a tolerance, and alignment ambiguity is the operational
  definition of a repeat region (no hand-maintained coordinates).

## Consequences

- After #17: no Python 2 anywhere; `src/condaLegacy` (Python 3.6, EOL) and the base env (Python 3.7,
  EOL) remain. A follow-up issue moves both to a supported Python and current tool versions (step 2).
- The goldens may be re-approved once, for Ragout 2.3, under the decision-7 bar.
- `src/conda2` stays on existing machines until users delete it.

## Addendum — 2026-11-29, during PR 2

**The exact pins solved** (no loosening): python 3.6.15, ragout 2.3, mummer 3.23, bcftools 1.11 (the
same build as in conda2), lofreq 2.1.3.1 (py36 build). One unpinned dependency differs: htslib 1.17
(conda2 had 1.11).

**`compare_legacy_env.sh` found one difference: lofreq `call-parallel`.** Plain `lofreq call` was
identical in both envs (98,193 tests, same records), so the C code and htslib 1.17 are not the
cause. The difference was in lofreq's own Python wrapper, `lofreq2_call_pparallel.py` (text
identical in both envs): its region-splitting stop condition
`biggest_length < total_length/(BIN_PER_THREAD*num_threads)` floors under Python 2 but not under
Python 3, so the genome is split differently and the dynamic SNV quality threshold moved
**48 → 51** (deterministic; the 24 variant records were identical on merlinVar). Changing that one
division to `//` under Python 3 reproduced the old env exactly (threshold 48, identical records).

**Decision (maintainer):** patch the wrapper at install time, restoring Python 2 behaviour exactly.
`src/scripts/utils/patch_condalegacy.sh` changes the two occurrences of that expression to `//`. It is
idempotent and fails loudly if the expected code isn't found (e.g. a different lofreq version), and
`install.sh` runs it on fresh and existing installs. With it, all four tools compare identical.

**Related, pre-existing, not changed here:** `call-parallel` undercounts its tests in **both** envs:
the threshold is 48–56 depending on the thread count, while plain `lofreq call` on the same data uses
69. So the SNP-calling module's results can depend on the threads chosen in the GUI. This is filed
as its own issue (SNP calling, alongside #48), because fixing it changes results.

## Addendum — 2026-12-05: the lofreq threshold numbers above don't reproduce (#63)

Re-measured on the merlinVar stage-6 `dedupped.bam` against its `merlin_genome.fasta`, as
`compare_legacy_env.sh` does. That covers both runs from 2026-11-29 (`f17a_var`, `f17b_var`) and a
current one, all with `-q 30 -Q 30`, the SNP-calling module's arguments:

| Command | Substitution tests | SNV quality threshold |
|---|---|---|
| `lofreq call` (lofreq's default `-q`/`-Q`) | 98,193 | 69 |
| `lofreq call -q 30 -Q 30` | 9,525 | 59 |
| `call-parallel`, patched wrapper (`//`), 1/2/4/8 threads | 9,525 | 60 |
| `call-parallel`, unpatched wrapper (`/`), 1/4/8 threads | 9,525 | 60 |
| `call-parallel`, `src/conda2` (Python 2), 4 threads | | 60 |

Every row gives the same 24 records.

- **The "69" above came from lofreq's default quality cut-offs.** It isn't the `-q 30 -Q 30` comparison, so "undercounts its tests" compared runs with different settings. lofreq's dynamic Bonferroni counts only tests actually performed, so stricter cut-offs give fewer tests and a lower threshold, by design.
- **Splitting doesn't lose tests:** the two genome halves give 4,686 + 4,839 = 9,525. `call-parallel` sums the per-region counts, so it matches `lofreq call` by design. The 59 against 60 is only rounding (59.79: `call` rounds down, the wrapper rounds to nearest).
- **The 48, 51 and 48–56 thresholds couldn't be reproduced** in any setup:
  - the module's exact command;
  - `compare_legacy_env.sh`'s PATH;
  - `src/conda2`;
  - the wrapper patched or unpatched.

  Their source in November is unknown.

**Consequences:**
- #63 (thread-dependent threshold) is closed as not reproducible.
- The install-time patch (`patch_condalegacy.sh`) is kept. It is harmless, and it made no difference to the threshold or the records on this data.
- The decision above stands as recorded. Only its stated measurements are corrected here.
