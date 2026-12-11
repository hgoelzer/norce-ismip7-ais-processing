#!/usr/bin/env python
"""
ISMIP7 AIS flux variables processing (Hgrid FL)

Converted from ISMIP7_variable_HgridFL_processing.ipynb to a plain Python script.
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
# Strings for file naming convention:
# ----------------------------------------------------------------------
domain_id = 'AIS'  # Ice Sheet name
source_id = 'NORCE'
ism_id = ISM_ID  # from config; can be overridden with --ism_id
set_id = SET_ID  # from config; can be overridden with --set_id

dayPerY = 365.
sPerY = 31536000.
rhoi = 917

fill_value = netCDF4.default_fillvals['f4']

# ----------------------------------------------------------------------
# Command line arguments (defaults reproduce the previous hard-coded run)
# ----------------------------------------------------------------------
parser = argparse.ArgumentParser(description='ISMIP7 AIS flux variables processing (Hgrid FL)')
parser.add_argument('--exp',       default='ssp585', help='Experiment name (e.g. historical, ssp126, ssp370, ssp585, ctrl2015, ocx)')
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
fileVarVel = f"{run_dir}/output.nc"


fieldFL = ['acabf', 'libmassbfgr', 'libmassbffl', 'dlithkdt',
           'licalvf', 'ligroundf', 'lifmassbf']
# nameCISM_FL = ['acab_applied_tavg','basal_mbal_flux_tavg*f_ground','basal_mbal_flux_tavg*f_float',
#           'dthck_dt','calving_flux_tavg', 'gl_flux_tavg','latmelt_flux_tavg']


fieldReady = ['acabf', 'dlithkdt', 'licalvf', 'ligroundf', 'lifmassbf']
nameCISM = ['acab_applied_tavg', 'dthck_dt', 'calving_flux_tavg', 'gl_flux_tavg', 'latmelt_flux_tavg']

fieldException = ['libmassbfgr', 'libmassbffl']
nameCISM = ['basal_mbal_flux_tavg*f_ground', 'basal_mbal_flux_tavg*f_float']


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

# Grounded/floating fractions. ice_mask is NOT applied: it is an integer snapshot
# mask and drops margin cells that carry real basal melt. Verified on the 16 km
# historical run: sum(basal_mbal_flux_tavg) = -826.86 Gt/yr (matches the model
# budget) but sum(basal_mbal_flux_tavg * ice_mask) = -607.80 Gt/yr, i.e. 219
# Gt/yr of melt is lost. f_ground_cell is fractional in [0,1].
f_ground_cell = nidsrc['f_ground_cell'][:, :, :]
f_ground = np.asarray(f_ground_cell, dtype=np.float64)
f_float  = 1.0 - f_ground


# acabf is an annual-mean flux, so it is taken from output_tavg.nc
# (acab_applied_tavg, m/yr of ice) rather than the end-of-step snapshot
# acab_applied in output.nc.
dthckdt_dst      = nidsrc['dthck_dt'][:, :, :]
latmelt_dst      = np.zeros_like(nidsrc['dthck_dt'][:, :, :])

nidsrc.close()

# The time-mean flux variables are written to a separate output_tavg.nc file
nidtavg = Dataset(f"{run_dir}/output_tavg.nc", 'r')
acab_dst         = nidtavg['acab_applied_tavg'][:, :, :]   # m/yr of ice
basal_flux_dst   = nidtavg['basal_mbal_flux_tavg'][:, :, :]
calving_flux_dst = nidtavg['calving_flux_tavg'][:, :, :]
nidtavg.close()

nt = len(time_dst)
nx = len(x_dst)
ny = len(y_dst)


print(f"nt={nt}, ny={ny}, nx={nx}")

# The time_range tag in the output filename is derived from the data:
# entry t (CISM year time_dst[t]) covers nominal year time_dst[t]-1, so the
# first/last nominal years are time_dst[0]-1 / time_dst[-1]-1. It therefore
# adjusts automatically when a run is extended by one year.
time_range = f"{int(time_dst[0])-1}-{int(time_dst[-1])-1}"
print('time_range =', time_range)


# ----------------------------------------------------------------------
# Time axes
# ----------------------------------------------------------------------
# CISM writes the first output at the end of the first simulation year:
# entry t (time_dst[t]) is the state / year-mean of nominal year time_dst[t]-1.
# FL fields (year-means) are assigned to the middle of the nominal year,
# Jul 1 of time_dst[t]-1; the bounds span that nominal year.
timeST = np.zeros(nt)
timeFL = np.zeros(nt)

for t in range(nt):
    timeST[t] = days_since_1850(int(time_dst[t]), 1, 1)      # time in days

for t in range(nt):
    timeFL[t] = days_since_1850(int(time_dst[t])-1, 7, 1)    # time in days

print(time_dst)


# ----------------------------------------------------------------------
# Main processing loop
# ----------------------------------------------------------------------
for field in fieldFL:

    # Create the field output file.
    dstFile = f"{dstDir}{field}_{domain_id}_{source_id}_{ism_id}_{ISM_member_id}_{ESM_id}_{forcing_member_id}_{exp}_{set_counter}_{time_range}.nc"

    # Removing the output file if it already exists.
    if os.path.isfile(dstFile):
        print('yup')
        os.remove(dstFile)

    print('Created field output file', dstFile)
    ncid = Dataset(dstFile, 'w')
    ncid.createDimension('time', None)
    ncid.createDimension('bnds', 2)

    time    = ncid.createVariable('time', 'f4', ('time'))
    time.bounds        = 'time_bnds'
    time.units         = "days since 1850-01-01"
    time.calendar      = "standard"
    time.axis          = "T"
    time.long_name     = "time"
    time.standard_name = "time"
    time[:] = timeFL[:]  # time in days since 1850

    # CF bounds variable: must be named 'time_bnds' to match time:bounds
    time_bnds = ncid.createVariable('time_bnds', 'f4', ('time', 'bnds',))
    time_bnds[:, 0] = np.array([days_since_1850(int(time_dst[t])-1, 1, 1) for t in range(nt)])
    time_bnds[:, 1] = timeST[:]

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


    if field in ['acabf']:
        acabf = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        acabf.units         = 'kg m-2 s-1'
        acabf.long_name     = 'surface mass balance flux'
        acabf.standard_name = 'land_ice_surface_specific_mass_balance_flux'
        acabf[:, :, :] = acab_dst[:, :, :]*rhoi/sPerY

    if field in ['libmassbfgr']:
        libmassbfgr = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        libmassbfgr.units         = 'kg m-2 s-1'
        libmassbfgr.long_name     = 'basal mass balance flux beneath grounded ice'
        libmassbfgr.standard_name = 'land_ice_basal_specific_mass_balance_flux'
        # The data request defines this variable only where there is grounded
        # ice; cells without grounded ice hold the fill value.
        # The SAME basal flux field is masked here and in libmassbffl by
        # f_ground and (1-f_ground), so the two add up to the full basal flux
        # without double counting. ice_mask is deliberately not applied.
        libmassbfgr[:, :, :] = np.where(f_ground[:, :, :] > 0,
                                        basal_flux_dst[:, :, :]*f_ground[:, :, :],
                                        netCDF4.default_fillvals['f4'])

    if field in ['libmassbffl']:
        libmassbffl = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        libmassbffl.units         = 'kg m-2 s-1'
        libmassbffl.long_name     = 'basal mass balance flux beneath floating ice'
        libmassbffl.standard_name = 'land_ice_basal_specific_mass_balance_flux'
        # The data request defines this variable only where there is floating
        # ice; cells without floating ice hold the fill value.
        libmassbffl[:, :, :] = np.where(f_float[:, :, :] > 0,
                                        basal_flux_dst[:, :, :]*f_float[:, :, :],
                                        netCDF4.default_fillvals['f4'])

    if field in ['dlithkdt']:
        dlithkdt = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        dlithkdt.units         = 'm s-1'
        dlithkdt.long_name     = 'ice thickness imbalance'
        dlithkdt.standard_name = 'tendency_of_land_ice_thickness'
        # The data request does not permit missing values in this variable:
        # any masked/fill cells (e.g. where there is no ice) are set to 0.
        dlithkdt[:, :, :] = np.ma.filled(dthckdt_dst[:, :, :]/sPerY, 0.0)

    if field in ['licalvf']:
        licalvf = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        licalvf.units         = 'kg m-2 s-1'
        licalvf.long_name     = 'calving flux'
        licalvf.standard_name = 'land_ice_specific_mass_flux_due_to_calving'
        # Temporary fix for positive values
        licalvf[:, :, :] = np.where(calving_flux_dst[:, :, :] > 0, 0, calving_flux_dst[:, :, :])

    if field in ['lifmassbf']:
        lifmassbf = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        lifmassbf.units         = 'kg m-2 s-1'
        lifmassbf.long_name     = 'loss of ice mass resulting from ice front melting'
        lifmassbf.standard_name = 'land_ice_specific_mass_flux_due_to_ice_front_melting'
        # The data request does not permit missing values in this variable:
        # any masked/fill cells (e.g. where there is no ice) are set to 0.
        lifmassbf[:, :, :] = np.ma.filled(latmelt_dst[:, :, :], 0.0)  # zeros - latmelt not available in NORCE output


    if field in ['ligroundf']:
        ligroundf = create_data_var(ncid, field, 'f4', ('time', 'y', 'x'), fill_value=netCDF4.default_fillvals['f4'])
        ligroundf.units         = 'kg m-2 s-1'
        ligroundf.long_name     = 'Flux of ice mass across the grounding line'
        ligroundf.standard_name = 'land_ice_specific_grounding_line_flux'
        ligroundf[:, :, :] = 0

    ncid.group = source_id
    ncid.model = ism_id
    ncid.contact_name = CONTACT_NAME
    ncid.contact_email = CONTACT_EMAIL
    ncid.crs = 'epsg:3031'
    ncid.close()
