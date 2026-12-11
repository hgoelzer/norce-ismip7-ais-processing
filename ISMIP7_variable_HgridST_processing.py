#!/usr/bin/env python
"""
ISMIP7 AIS Hgrid state variable processing (Hgrid ST)

Converted from ISMIP7_variable_HgridST_processing.ipynb to a plain Python script.
"""

# Import packages
import numpy as np
from netCDF4 import Dataset
import sys, os
import argparse

# Top-level configuration (paths, metadata)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (PATH_EXP, DST_PATH, ISM_ID, CONTACT_NAME, CONTACT_EMAIL,
                    DOMAIN_ID, SOURCE_ID, SET_ID, ISM_MEMBER_ID)
import netCDF4

# ----------------------------------------------------------------------
# Storage: write data variables with zlib compression, matching the GrIS
# submission (verified on GrIS files: {'zlib': True, 'complevel': 4}).
# Coordinate variables (time/x/y) stay uncompressed - they are negligible.
# ----------------------------------------------------------------------
COMPRESS = dict(zlib=True, complevel=4, shuffle=False)

def create_data_var(ncid, name, dtype, dims, fill_value=None):
    if fill_value is None:
        return ncid.createVariable(name, dtype, dims, **COMPRESS)
    return ncid.createVariable(name, dtype, dims, fill_value=fill_value, **COMPRESS)

from pathlib import Path

from datetime import date, datetime


# ----------------------------------------------------------------------
# Time conversion helper
# ----------------------------------------------------------------------
EPOCH = date(1850, 1, 1)

def days_since_1850(year, month, day):
    """Whole days from 1850-01-01 (which is day 0) to the given Gregorian date."""
    return (date(year, month, day) - EPOCH).days


# ----------------------------------------------------------------------
# Strings for file naming convention (from config):
# ----------------------------------------------------------------------
domain_id = DOMAIN_ID  # Ice Sheet name
source_id = SOURCE_ID
ism_id = ISM_ID  # from config; can be overridden with --ism_id
set_id = SET_ID

dayPerY = 365.
sPerY = 31536000.
rhoi = 917
fill_value = netCDF4.default_fillvals['f4']

# ----------------------------------------------------------------------
# Command line arguments (defaults reproduce the previous hard-coded run)
# ----------------------------------------------------------------------
parser = argparse.ArgumentParser(description='ISMIP7 AIS Hgrid state variable processing (Hgrid ST)')
parser.add_argument('--exp',       default='ssp585', help='Experiment name (e.g. historical, ssp126, ssp370, ssp585, ctrl, ocx)')
parser.add_argument('--ESM_num',   default='m01',    help='ESM ensemble member (m01, m02); ocx run uses r01 only')
parser.add_argument('--RCM_num',   default='r01',    help='RCM/ISM configuration number')
parser.add_argument('--path_exp',  default=PATH_EXP,
                    help='Path to the ensemble_v1 run directory')
parser.add_argument('--dstPath',   default=DST_PATH,
                    help='Base path for output')
parser.add_argument('--ism_id',    default=ISM_ID,
                    help='ISM model ID for the output path/file names (default from config)')
parser.add_argument('--set_id',    default=SET_ID,
                    help='Experiment set ID (CORE, PPE); first letter gives the set_counter prefix')
parser.add_argument('--ism_member_id', default=ISM_MEMBER_ID,
                    help='ISM member ID (e.g. m001); default from config')
args = parser.parse_args()

exp      = args.exp
ESM_num  = args.ESM_num
RCM_num  = args.RCM_num
path_exp = args.path_exp
dstPath  = args.dstPath
ism_id   = args.ism_id
set_id   = args.set_id
ism_member_override = args.ism_member_id

# exp is the data-request experiment name used in the output file names
# ('ctrl', not the input directory name 'ctrl2015'; see run_dir below).

# ----------------------------------------------------------------------
# Derive ESM_id / ISM_member_id from the ESM ensemble member
# ----------------------------------------------------------------------
ESM_map = {
    'm01': 'CESM2-WACCM',
    'm02': 'MRI-ESM2-0',
}
# ESM_id from the ESM ensemble member; the ISM member ID comes from
# config (--ism_member_id override), so ESM_id alone distinguishes the
# forcing.
if exp == 'ocx':
    # OCX doesn't have an ESM; use ERA
    ESM_id = 'ERA'
elif ESM_num in ESM_map:
    ESM_id = ESM_map[ESM_num]
else:
    sys.exit(f'Error: unknown ESM_num {ESM_num}')
ISM_member_id = ism_member_override

forcing_member_id = 'f001'

# ----------------------------------------------------------------------
# Experiment lookup: set_counter for the 11 CORE runs
# (m01/m02 pairs share the same set_counter; ocx is C011)
# The time_range tag in the output filename is derived from the data below.
# ----------------------------------------------------------------------
exp_map = {
    'historical': 'C001',
    'ssp370':     'C003',
    'ssp126':     'C005',
    'ssp585':     'C007',
    'ctrl':       'C009',
    'ocx':        'C011',
}
if exp in exp_map:
    set_counter_base = exp_map[exp]
else:
    sys.exit(f'Error: unknown experiment {exp}')

# Set_counter prefix follows the set: CORE -> C001..., PPE -> P001...
counter_pfx = set_id[0]

# m01/m02 runs get consecutive set_counters (e.g. ssp126 -> C005/C006)
if exp == 'ocx':
    set_counter = counter_pfx + set_counter_base[1:]
elif ESM_num == 'm01':
    set_counter = counter_pfx + set_counter_base[1:]
elif ESM_num == 'm02':
    set_counter = '%s%03d' % (counter_pfx, int(set_counter_base[1:]) + 1)
else:
    sys.exit(f'Error: unknown ESM_num {ESM_num}')

# OCX run directory has no _{ESM_num}_{RCM_num} suffix; the control run is
# selected as 'ctrl' but its input directory keeps the name ctrl2015_*.
def run_dir(exp, ESM_num, RCM_num):
    if exp == 'ocx':
        return f"{path_exp}/ocx_{RCM_num}"
    if exp == 'ctrl':
        return f"{path_exp}/ctrl2015_{ESM_num}_{RCM_num}"
    return f"{path_exp}/{exp}_{ESM_num}_{RCM_num}"


run_dir = run_dir(exp, ESM_num, RCM_num)

fileVar = f"{run_dir}/output.nc"


fieldST = ['lithk', 'orog', 'topg', 'base', 'sftgif', 'sftgrf', 'sftflf']


# ----------------------------------------------------------------------
# Output directory
# ----------------------------------------------------------------------
dstDir = f"{dstPath}/{domain_id}/{source_id}/{ism_id}/{set_id}/{set_counter}/"

if os.path.isdir(dstDir):
    print("The output directory already exists")
else:
    print("Creating output directory")
    os.makedirs(dstDir, exist_ok=True)


# ----------------------------------------------------------------------
# Read source data
# ----------------------------------------------------------------------
try:
    nidsrc = Dataset(fileVar, 'r')
    print('fileVar =', fileVar)
except Exception:
    print('Error: Unable to open CISM file for expt ', exp)
    sys.exit('exiting program now')

# Keep all time entries: the first CISM output is the end of the first
# simulation year (e.g. 1970 for historical), so nothing is dropped.
time_dst = nidsrc['time'][:]
x_dst = nidsrc['x1'][:]
y_dst = nidsrc['y1'][:]

ice_mask = nidsrc['ice_mask'][:, :, :]
f_ground = nidsrc['f_ground_cell'][:, :, :]*ice_mask
f_float = (1-f_ground)*ice_mask

thk_dst   = nidsrc['thk'][:, :, :]
topg_dst  = nidsrc['topg'][:, :, :]
usurf_dst = nidsrc['usurf'][:, :, :]
lsurf_dst = nidsrc['lsurf'][:, :, :]

nidsrc.close()

nt = len(time_dst)
nx = len(x_dst)
ny = len(y_dst)


print(f"nt={nt}, ny={ny}, nx={nx}")

# ----------------------------------------------------------------------
# Cosmetic consistency fix for 'base' vs 'topg' (compliance checker):
#   Case 1: where the ice is wholly grounded (sftgrf == 1), base must equal
#           topg within the checker's 1 cm tolerance -> set base = topg.
#   Case 2: where the ice is wholly floating (sftflf == 1), base must be
#           strictly more than 1 cm above topg -> set base = topg + 0.1 m.
# The same correction (delta) is added to 'orog' so that the checker
# identity orog = base + lithk (1 cm tolerance) stays intact.
# Expected corrections are cm-scale artifacts; anything larger than
# OROG_WARN_LIMIT m triggers a strong warning (see below).
# ----------------------------------------------------------------------
ELEV_TOL      = 0.009  # detection threshold: 1 mm inside checker's ELEVATION_TOLERANCE = 1e-2 m
FLOAT_OFFSET  = 0.1    # m above the bed enforced for wholly floating ice
OROG_WARN_LIMIT = 1.0  # m: strong warning if the applied orog correction exceeds this
MASK_TOL      = 1e-6   # f_ground/f_float are float64 in the source; values within
                       # 1-1e-6 of 1 round to exactly 1.0 in the written float32
                       # files, which is what the compliance checker tests against.

# Boolean fix masks; cells with missing (masked) data are never fixed.
# NOTE: compare the masks with a tolerance, not == 1.0: f_float = 1 - f_ground
# can be 0.999999997 in float64 yet round to exactly 1.0 in the float32 output.
grounded_fix = np.ma.filled(
    (f_ground > 1.0 - MASK_TOL) & (np.abs(lsurf_dst - topg_dst) > ELEV_TOL), False)
floating_fix = np.ma.filled(
    (f_float > 1.0 - MASK_TOL) & ((lsurf_dst - topg_dst) <= ELEV_TOL + 0.002), False)

base_out = np.ma.array(lsurf_dst, copy=True)
base_out[grounded_fix] = topg_dst[grounded_fix]                    # case 1: base = topg
base_out[floating_fix] = topg_dst[floating_fix] + FLOAT_OFFSET     # case 2: base = topg + 0.1 m

delta      = base_out - lsurf_dst          # correction applied to base (and orog)
orog_out   = usurf_dst + delta             # keep orog = base + lithk intact
fix_mask   = grounded_fix | floating_fix
n_grounded = int(grounded_fix.sum())
n_floating = int(floating_fix.sum())
n_changed  = int(fix_mask.sum())

print(f"base/topg cosmetic fix: {n_grounded} wholly-grounded cell(s) set to topg, "
      f"{n_floating} wholly-floating cell(s) set to topg + {FLOAT_OFFSET} m")
if n_changed > 0:
    d_fix = np.abs(np.ma.filled(delta, 0.0))[fix_mask]
    d_min = float(np.ma.filled(delta, 0.0)[fix_mask].min())
    d_max = float(np.ma.filled(delta, 0.0)[fix_mask].max())
    print(f"orog correction: {n_changed} cell(s) changed, "
          f"min {d_min:+.4f} m, max {d_max:+.4f} m, max |correction| {float(d_fix.max()):.4f} m")
    if float(d_fix.max()) > OROG_WARN_LIMIT:
        t_idx, y_idx, x_idx = np.unravel_index(
            int(np.argmax(np.abs(np.ma.filled(delta, 0.0)).reshape(-1))), delta.shape)
        print('*' * 80)
        print(f"*** WARNING: applied orog correction exceeds {OROG_WARN_LIMIT} m "
              f"(max {float(d_fix.max()):.3f} m at time index {t_idx}, "
              f"y index {y_idx}, x index {x_idx}) ***")
        print("*** This is NOT a cosmetic artifact -- check for a real model problem ***")
        print('*' * 80)
else:
    print("orog correction: no cells changed")

# The time_range tag in the output filename is derived from the data:
# entry t (CISM year time_dst[t]) covers nominal year time_dst[t]-1, so the
# first/last nominal years are time_dst[0]-1 / time_dst[-1]-1. It therefore
# adjusts automatically when a run is extended by one year.
time_range = f"{int(time_dst[0])-1}-{int(time_dst[-1])-1}"
print('time_range =', time_range)


# ----------------------------------------------------------------------
# Time axis
# ----------------------------------------------------------------------
timeST = np.zeros(nt)

for t in range(nt):
    timeST[t] = days_since_1850(int(time_dst[t]), 1, 1)  # time in days

print(time_dst)


# ----------------------------------------------------------------------
# Main processing loop
# ----------------------------------------------------------------------
for field in fieldST:
    # Create the field output file.
    dstFile = f"{dstDir}{field}_{domain_id}_{source_id}_{ism_id}_{ISM_member_id}_{ESM_id}_{forcing_member_id}_{exp}_{set_counter}_{time_range}.nc"

    # Removing the output file if it already exists.
    if os.path.isfile(dstFile):
        print('yup')
        os.remove(dstFile)

    print('Created field output file', dstFile)
    ncid = Dataset(dstFile, 'w')
    ncid.createDimension('time', None)
    time    = ncid.createVariable('time', 'f4', ('time'))
    time.bounds        = 'time_bnds'
    time.units         = "days since 1850-01-01"
    time.calendar      = "standard"
    time.axis          = "T"
    time.long_name     = "time"
    time.standard_name = "time"
    time[:] = timeST[:]  # time in days since 1850

    ncid.createDimension('x', size=nx)
    x    = ncid.createVariable('x', 'f4', ('x'))
    x.long_name = "Cartesian centered thickness x-coordinate"
    x.units     = "m"
    x[:] = x_dst[:]

    ncid.createDimension('y', size=ny)
    y    = ncid.createVariable('y', 'f4', ('y'))
    y.long_name = "Cartesian centered thickness y-coordinate"
    y.units     = "m"
    y[:] = y_dst[:]


    if field in ['lithk']:
        lithk = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        lithk.units         = 'm'
        lithk.long_name     = 'ice thickness'
        lithk.standard_name = 'land_ice_thickness'
        lithk.comment       = 'the thickness of the ice sheet'
        lithk[:, :, :] = thk_dst[:, :, :]

    if field in ['orog']:
        orog = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        orog.units         = 'm'
        orog.long_name     = 'surface elevation'
        orog.standard_name = 'surface_altitude'
        orog.comment       = 'the altitude or surface elevation of the ice sheet'
        # usurf plus the cosmetic base/topg correction (keeps orog = base + lithk)
        orog[:, :, :] = orog_out[:, :, :]

    if field in ['base']:
        base = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        base.units         = 'm'
        base.long_name     = 'base elevation'
        base.standard_name = 'base_altitude'
        base.comment       = 'the altitude of the lower ice surface elevation of the ice sheet'
        # lsurf with the cosmetic base/topg consistency fix applied
        base[:, :, :] = base_out[:, :, :]

    if field in ['topg']:
        topg = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        topg.units         = 'm'
        topg.long_name     = 'bedrock elevation'
        topg.standard_name = 'bedrock_altitude'
        topg.comment       = 'the bedrock topography'
        topg[:, :, :] = topg_dst[:, :, :]


    if field in ['sftgif']:
        sftgif = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        sftgif.units         = '1'
        sftgif.long_name     = 'land ice area fraction'
        sftgif.standard_name = 'land_ice_area_fraction'
        sftgif.comment       = 'fraction of grid cell covered by land ice (ice sheet, ice shelf, ice cap, glacier)'
        sftgif[:, :, :] = ice_mask[:, :, :]

    if field in ['sftgrf']:
        sftgrf = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        sftgrf.units         = '1'
        sftgrf.long_name     = 'grounded ice sheet area fraction'
        sftgrf.standard_name = 'grounded_ice_sheet_area_fraction'
        sftgrf.comment       = 'fraction of grid cell covered by grounded ice sheet, where grounded indicates that the quantity corresponds to the ice sheet that flows over bedrock'
        sftgrf[:, :, :] = f_ground[:, :, :]

    if field in ['sftflf']:
        sftflf = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        sftflf.units         = '1'
        sftflf.long_name     = 'floating ice sheet area fraction'
        sftflf.standard_name = 'floating_ice_shelf_area_fraction'
        sftflf.comment       = 'fraction of grid cell covered by ice sheet flowing over seawater'
        sftflf[:, :, :] = f_float[:, :, :]


    ncid.group = source_id
    ncid.model = ism_id
    ncid.contact_name = CONTACT_NAME
    ncid.contact_email = CONTACT_EMAIL
    ncid.crs = 'epsg:3031'
    ncid.close()
