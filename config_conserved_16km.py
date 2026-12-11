#!/usr/bin/env python
"""
Configuration for the ISMIP7 NORCE AIS processing scripts.

CONSERVED TREE, 16 km PPEcore (branch hgoelzer/fix-conservation).

Writes to .../ISMIP7-NORCE/data_processing_conserved, leaving the accepted
submission under .../ISMIP7-NORCE/data_processing/AIS/... untouched for
comparison.
"""

import os

# ----------------------------------------------------------------------
# Path to the CISM model output (ensemble_v1 run directory), 16 km
# ----------------------------------------------------------------------
PATH_EXP = '/nird/datapeak/NS11016K/users/heig/CISM/AIS/ais_16km_ismip7/AIS_16km_v01_geo01_ghf01_smb03_bas01_otf01_mel02_tun01_pow/ensemble_v1'

# ----------------------------------------------------------------------
# Base path for the ISMIP7 output data - the conserved (v2) tree
# ----------------------------------------------------------------------
DST_PATH = '/nird/datalake/NS11016K/users/heig/ISMIP7-NORCE/data_processing_conserved'

ISM_ID = 'CISM'

DOMAIN_ID = 'AIS'
SOURCE_ID = 'NORCE'
SET_ID = 'PPE'
ISM_MEMBER_ID = 'm002'
CONTACT_NAME = 'Heiko Goelzer'
CONTACT_EMAIL = 'heig@norceresearch.no'

REPO_DIR = os.path.dirname(os.path.abspath(__file__))
