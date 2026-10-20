#!/usr/bin/env python3
"""Offline analysis for finalized coverage records, or display frozen design."""
import sys
if '--records' in sys.argv:
 from analysis import main
 sys.argv += ['--experiment','coverage']
 main()
else:
 from common import execute
 execute('coverage')
