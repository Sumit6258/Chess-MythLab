# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Position Foundry: reproducible position datasets with provenance.

Modules:
    sources     PGN (plain or zstd) and FEN-list inputs, streamed
    sampling    deterministic choice of plies per game
    quality     static exchange evaluation, quiet test, quality score
    records     the flat position record and its Parquet schema
    transforms  derived positions (colour swap), labelled as constructed
    writer      buffered, deduplicating, resumable Parquet writer
    reader      filtered queries, keyset pagination, statistics, export
    params      validated generation parameters and filter specs
    service     dataset creation, availability, listing and removal
    jobs        the generation job executed by the worker
"""
