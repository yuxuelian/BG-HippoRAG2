#!/usr/bin/env python3
"""Offline analysis for finalized reasoning records, or display frozen design."""
import sys
if '--records' in sys.argv:
 from analysis import main
 sys.argv += ['--experiment','reasoning']
 main()
else:
 from common import execute
 execute('reasoning')
