# Main-branch integration verification

Verification date: October 11, 2026 (Asia/Jakarta).

## Branch coverage

Remote references were refreshed with `git fetch origin`. Local `main` contains
the tips of `dev_wilton`, `origin/dev_wilton`, `origin/dev_irman`,
`origin/dev_ken`, and `origin/main`. No additional development commits remained
to merge. Source branches were retained; nothing was pushed to GitHub.

Run `python integration/verify_branches.py` after fetching to repeat this check.

## Completed checks

- All 154 configuration/artifact preservation checks passed, and all original
  top-level folders remain present.
- All four HTTP portal tests passed.
- All 14 Gelochip tests passed after the source fixes (84.66 seconds; dependency
  deprecation warnings remain).
- Gelochip Studio's production frontend build passed with Vite 5.4.21.
- AnoaChip's TypeScript check and production frontend build passed with Vite 5.4.21.
- PandaChip's TypeScript check and production frontend build passed with Vite 6.4.3.

Frontend dependencies and build outputs were placed in the ignored
`integration-audit/build-check/` directory. Original frontend dependencies,
build folders, configuration files, and design outputs were not overwritten.

## Backend fixes found through testing

The Gelochip test suite initially reported seven failures and seven passes.
The failures revealed wrapper-to-generator API mismatches:

- MOSFET wrappers supplied `interfinger_topmet`, but the bundled NMOS/PMOS
  generators did not expose it. That option now passes through the generator
  and multiplier array to the actual inter-finger geometry.
- The current-mirror wrapper supplied `multipliers` to a single-row multiplier
  API that did not accept it. The redundant argument was removed.
- The differential-pair wrapper used parameters from a different generator
  interface. It now passes dimensions, finger count, and transistor polarity
  to the bundled common-centroid generator. Documentation describes its exposed
  tail node accurately; unsupported tail-sizing and placement requests produce
  an explicit error rather than silently being ignored.

The suite was rerun using Ubuntu's Python 3.12 and packages already present
in the repository's Linux environment, without modifying that environment.

## Runtime requirements and limits

The existing `.venv/bin/python` symlink points to `/usr/local/bin/python3`,
which is absent in this Ubuntu instance. Create a separate environment using
the documented setup instructions for regular operation; do not overwrite the
preserved environment to repair it.

AnoaChip's required `modules/gLayout/` checkout is missing. Docker's Linux
engine is unavailable, and the current shell does not provide Go, ngspice, or
Ollama. Magic and Netgen are present in Ubuntu. Consequently, complete
PandaChip/AnoaChip backend execution and an LLM-to-GDS simulation/DRC/LVS run
have not been established by these checks.

The web builds, branch checks, and unit tests validate their tested components.
They do not establish circuit performance, cross-engine handoff, or tapeout
readiness. Automatic schematic-to-layout orchestration remains a roadmap item.
