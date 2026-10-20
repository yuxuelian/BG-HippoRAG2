#!/usr/bin/env python3
"""Offline suffciency strata from finalized records, or the raw projection helper."""
import sys
if '--records' in sys.argv:
 from analysis import main
 sys.argv += ['--experiment','sufficiency']
 main()
else:
 from common import execute
 execute('sufficiency')
