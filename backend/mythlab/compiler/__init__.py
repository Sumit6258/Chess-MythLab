# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The Myth Compiler: from a chess principle to a locked, reproducible experiment.

* ``spec``: ``ExperimentSpec`` version 1, the contract with Phases 5 and 6.
* ``templates``: versioned YAML templates that turn parameters into a spec.
* ``vocabulary`` and ``extract``: documented phrases mapped to concepts;
  unsupported phrases are reported, never guessed.
* ``population``: the filters a spec may use and how units are drawn from
  Foundry datasets, deterministically from the spec's seed.
* ``transforms``: arm transforms (piece substitution, knight relocation) with
  the methodology's validity checks.
* ``service``: drafts, live counts, previews, locking, versions, verification.

Phase 4 stops before evaluation: nothing here runs an engine.
"""
