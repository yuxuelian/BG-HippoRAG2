#!/usr/bin/env python3
"""Offline analysis for finalized sensitivity records, or display frozen design."""
import sys
if '--records' in sys.argv:
 from analysis import main
 sys.argv += ['--experiment','sensitivity']
 main()
else:
 from common import execute
 execute('sensitivity')
