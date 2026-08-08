#!/usr/bin/env python3
"""
Cron-friendly entry point: `python scan.py`

Thin wrapper so the scanner can be run directly from the project root
without installing the package (`pip install -e .` also works and gives you
the `flip-scanner` / `flip-scanner-viewer` commands instead).
"""

from flip_scanner.scan import main

if __name__ == "__main__":
    main()
