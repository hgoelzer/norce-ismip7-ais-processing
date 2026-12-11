#!/usr/bin/env python
"""
Top-level configuration for the ISMIP7 NORCE AIS processing scripts.

TEST CONFIG for the mass-conservation fix (branch hgoelzer/fix-conservation).

Identical to config_16km.py except that DST_PATH points at an isolated test
tree, so the accepted submission under
    /nird/datalake/NS11016K/users/heig/ISMIP7-NORCE/data_processing/AIS/...
is never written to and stays intact for comparison.

Use with:
    python run_all_PPEcore.py --config config_fixtest_16km.py --exp P001
"""

import os

# ----------------------------------------------------------------------
# Path to the CISM model output (ensemble_v1 run directory)
# ----------------------------------------------------------------------
PATH_EXP = '/nird/datapeak/NS11016K/users/heig/CISM/AIS/ais_16km_ismip7/AIS_16km_v01_geo01_ghf01_smb03_bas01_otf01_mel02_tun01_pow/ensemble_v1'

# ----------------------------------------------------------------------
# Base path for the ISMIP7 output data
# ISOLATED TEST TREE - the accepted submission is not touched.
# ----------------------------------------------------------------------
DST_PATH = '/nird/datalake/NS11016K/users/heig/ISMIP7-NORCE/data_processing_fixtest'

# ----------------------------------------------------------------------
# ISM model ID used in the output directory tree and file names
# ----------------------------------------------------------------------
ISM_ID = 'CISM'

# ----------------------------------------------------------------------
# Metadata written as global attributes in the output files
# ----------------------------------------------------------------------
DOMAIN_ID = 'AIS'       # Ice sheet
SOURCE_ID = 'NORCE'     # Modelling group (also global attribute `group`)
SET_ID = 'PPE'          # Experiment set (also gives the set_counter prefix)
ISM_MEMBER_ID = 'm002'  # ISM member ID in the output file names (PPEcore)
CONTACT_NAME = 'Heiko Goelzer'
CONTACT_EMAIL = 'heig@norceresearch.no'

# Directory containing this config file (repo root)
REPO_DIR = os.path.dirname(os.path.abspath(__file__))
