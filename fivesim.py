#!/usr/bin/env python3
"""Unified CLI shim for the fivesim library."""

import sys

from fivesim.cli import main

if __name__ == '__main__':
    sys.exit(main() or 0)
