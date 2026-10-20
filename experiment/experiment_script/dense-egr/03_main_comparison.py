#!/usr/bin/env python3
"""Offline analysis for finalized main records, or display frozen design."""
import sys
if '--records' in sys.argv:
 from analysis import main
 sys.argv += ['--experiment','main']
 main()
else:
 from common import execute
 execute('main')
