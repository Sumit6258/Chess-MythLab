# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Puzzles: a balanced, validated selection from the Lichess puzzle database.

The Lichess puzzle database is released under CC0. The local lab downloads it
once into the data directory on the external drive (``download``), streams it
(``lichess``), checks every solution with python-chess (``validate``), keeps a
deterministic selection balanced across difficulty bands and tactical motifs
(``selection``), and stores it as a collection with its provenance
(``collections``). ``mythlab puzzles publish`` writes the public site's static
puzzle packs: an index plus one file per difficulty band, so a visitor only
downloads the band they choose.
"""
