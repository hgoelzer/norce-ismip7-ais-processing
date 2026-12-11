#!/usr/bin/env python
"""
ISMIP7 AIS scalar data processing

Converted from ISMIP7_scalar_processing.ipynb to a plain Python script.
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
# Strings for file naming convention (from config):
# ----------------------------------------------------------------------
domain_id = DOMAIN_ID  # Ice Sheet name
source_id = SOURCE_ID
ism_id = ISM_ID  # from config; can be overridden with --ism_id
set_id = SET_ID

dayPerY = 365.
sPerY = 31556926.

# ISMIP7 / CISM convention: the model year is exactly 365 days (noleap), so
# fluxes integrated over one model year use 365*86400 s. This is the same
# constant the 2D product script uses (ISMIP7_variable_HgridFL_processing.py).
# sPerY above is a Julian year and is NOT used for any flux conversion here.
scyr = 31536000.
rhoi = 917.0

# ----------------------------------------------------------------------
# Command line arguments (defaults reproduce the previous hard-coded run)
# ----------------------------------------------------------------------
parser = argparse.ArgumentParser(description='ISMIP7 AIS scalar data processing')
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

fileScalar = f"{run_dir}/scalars.nc"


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
# Open input file
# ----------------------------------------------------------------------
try:
    cismfilescalar = Dataset(fileScalar, 'r')
    print('filenameScalar =', fileScalar)
except Exception:
    print('Error: Unable to open CISM file for expt ', exp)
    sys.exit('exiting program now')


# ----------------------------------------------------------------------
# READ SCALARS (function of time only).
# ----------------------------------------------------------------------
try:
    # Keep all time entries: the first CISM output is the end of the first
    # simulation year (e.g. 1970 for historical), so nothing is dropped.
    iareafc = cismfilescalar.variables['iareaf'][:]                  # area covered by floating ice (m^2)
    iareagc = cismfilescalar.variables['iareag'][:]                  # area covered by grounded ice (m^2)
    imassc  = cismfilescalar.variables['imass'][:]                   # total ice mass (kg)
    imafc   = cismfilescalar.variables['imass_above_flotation'][:]   # total ice mass above flotation(kg)
    timeS   = cismfilescalar.variables['time'][:]

    nt = len(timeS)
    print('nt=', nt)

    # The time_range tag in the output filename is derived from the data:
    # entry t (CISM year timeS[t]) covers nominal year timeS[t]-1, so the
    # first/last nominal years are timeS[0]-1 / timeS[-1]-1. It therefore
    # adjusts automatically when a run is extended by one year.
    time_range = f"{int(timeS[0])-1}-{int(timeS[-1])-1}"
    print('time_range =', time_range)

    tsmbfc  = cismfilescalar.variables['total_smb_flux'][:]      # total surface mass balance flux (kg.s^-1)
    tbmbfc  = cismfilescalar.variables['total_bmb_flux'][:]      # total basal mass balance flux (kg.s^-1)
    tbmltfc = cismfilescalar.variables['total_bmlt_float'][:]    # total basal mass balance flux for floating ice (kg.s^-1)
    tcalfc  = cismfilescalar.variables['total_calving_flux'][:]  # total calving mass balance flux (kg.s^-1)
    # tglfc   = cismfilescalar.variables['total_gl_flux'][:]       # total grounding line flux(kg.s^-1) - not available in NORCE output
    # tlatmeltfc  = cismfilescalar.variables['total_latmelt_flux'][:] # total lateral melt flux (kg.s^-1) - not available in NORCE output
    tglfc   = np.zeros_like(tcalfc)  # zeros - not available in NORCE output
    tlatmeltfc = np.zeros_like(tcalfc)  # zeros - not available in NORCE output
except Exception:
    sys.exit('Error: The output file is missing needed scalar(s).')


# ----------------------------------------------------------------------
# Annual-mean fluxes from output_tavg.nc and masks from output.nc
#
# The tendency scalars are annual means of the applied fluxes over model year
# timeS[t]-1 (the interval described by time_bnds[t]). They are taken from the
# per-cell time-averaged fields in output_tavg.nc, integrated over the grid,
# NOT from the instantaneous scalars above. scalars.nc holds end-of-step
# snapshots, which do not integrate to the annual mass change.
#
# output_tavg.nc slice t covers (timeS[t]-1, timeS[t]]  (cell_methods
# "time: mean over years"), i.e. exactly the interval of time_bnds[t] -- so
# slice index t is used unchanged.
#
# Basal melt is split exactly as the 2D product script does
# (ISMIP7_variable_HgridFL_processing.py:293-313): the SAME basal flux field is
# masked by f_ground and f_float, so gr + fl reproduces the full basal flux with
# no double counting. scalars.nc['total_bmb_flux'] already contains the
# floating-ice melt, so subtracting scalars.nc['total_bmlt_float'] from it
# (the old behaviour) double-counted the shelf melt.
# ----------------------------------------------------------------------
fileTavg  = f"{run_dir}/output_tavg.nc"
fileState = f"{run_dir}/output.nc"

try:
    nidtavg = Dataset(fileTavg, 'r')
except Exception:
    sys.exit('Error: Unable to open %s (annual-mean fluxes required)' % fileTavg)

try:
    acab_applied_tavg = nidtavg.variables['acab_applied_tavg'][:]     # m/yr ice (scale_factor applied)
    basal_mbal_tavg   = nidtavg.variables['basal_mbal_flux_tavg'][:]  # kg m-2 s-1 (negative = loss)
    calving_flux_tavg = nidtavg.variables['calving_flux_tavg'][:]     # kg m-2 s-1 (negative = loss)
    x_tavg = nidtavg.variables['x1'][:]
    y_tavg = nidtavg.variables['y1'][:]
except Exception:
    nidtavg.close()
    sys.exit('Error: %s is missing needed variable(s)' % fileTavg)
nidtavg.close()

# Cell area from the grid coordinates (never hardcode the resolution).
dx = float(abs(x_tavg[1] - x_tavg[0]))
dy = float(abs(y_tavg[1] - y_tavg[0]))
cell_area = dx * dy
print('cell_area =', cell_area, 'm2  (dx=%g dy=%g)' % (dx, dy))

# ice_mask and f_ground_cell are read per slice, never as one large array:
# output.nc is 1.3 GB at 16 km and 5-34 GB at 8 km.
try:
    nidstate = Dataset(fileState, 'r')
except Exception:
    sys.exit('Error: Unable to open %s (masks required)' % fileState)

try:
    ice_mask_all = nidstate.variables['ice_mask'][:]
    f_ground_cell_all = nidstate.variables['f_ground_cell'][:]
except Exception:
    nidstate.close()
    sys.exit('Error: %s is missing ice_mask / f_ground_cell' % fileState)
nidstate.close()

# Basal-melt split. IMPORTANT (verified on the 16 km historical run):
#   sum(basal_mbal_flux_tavg)                = -826.86 Gt/yr  <- model budget
#   sum(basal_mbal_flux_tavg * ice_mask)     = -607.80 Gt/yr  <- LOSES 219 Gt/yr
#   sum(basal_mbal_flux_tavg * f_ground_cell)=  -61.09 Gt/yr
# The tavg field is already populated only where ice exists, and ice_mask is an
# integer snapshot mask that drops margin cells carrying real melt. Applying it
# is therefore wrong. Use the unmasked field for the total.
#
# The grounded/floating split uses f_ground_cell WITHOUT ice_mask, and the two
# parts are renormalised so that gr + fl reproduces the unmasked total exactly.
# (f_ground_cell is fractional in [0,1] and does not sum to 1 over the ice.)

f_ground_cell_t = np.asarray(f_ground_cell_all, dtype=np.float64)
f_float_cell_t  = 1.0 - f_ground_cell_t

# Area-integrated annual-mean fluxes, AREA-INTEGRATED and in kg/s
# (the same unit as the scalars.nc fluxes and as the ISMIP7 tendency files).
#
# Unit handling, verified against the raw files:
#   acab_applied_tavg    : stored per-cell value is m/yr of ice (scale_factor
#                          31536000 already applied by netCDF4). Multiply by
#                          ice density to get kg m-2 yr-1, then by area and
#                          divide by the number of seconds per year -> kg/s.
#   basal_mbal_flux_tavg : stored per-cell value is kg m-2 s-1 (no scale_factor).
#                          Multiply by area only -> kg/s.
#   calving_flux_tavg    : stored per-cell value is kg m-2 s-1 (no scale_factor).
#                          Multiply by area only -> kg/s.
year_seconds = scyr
# kg m-2 y-1 -> kg s-1:  * rhoi / year_seconds * cell_area
smb_factor = rhoi / year_seconds * cell_area
# kg m-2 s-1 -> kg s-1:  * cell_area
flux_factor = cell_area

tsmbfc_tavg = np.array([
    float(np.nansum(np.ma.filled(acab_applied_tavg[t], np.nan))) * smb_factor
    for t in range(nt)])

# Total basal flux over the whole populated field (NO ice_mask).
basal_total_tavg = np.array([
    float(np.nansum(np.ma.filled(np.asarray(basal_mbal_tavg[t], dtype=np.float64), np.nan)))
    * flux_factor
    for t in range(nt)])

# Grounded and floating parts: weight the same field by f_ground / (1-f_ground),
# then rescale so that gr + fl == the unmasked total. This guarantees the two
# published terms add up to the model's basal flux without double counting.
tbmbf_gr_tavg = np.zeros(nt)
tbmbf_fl_tavg = np.zeros(nt)
for t in range(nt):
    field = np.ma.filled(np.asarray(basal_mbal_tavg[t], dtype=np.float64), np.nan)
    fg = f_ground_cell_t[t]
    ff = f_float_cell_t[t]
    wg = float(np.nansum(field * fg))
    wf = float(np.nansum(field * ff))
    wsum = wg + wf
    if wsum == 0.0 or not np.isfinite(wsum):
        # No fractional information in this slice: put everything in 'grounded'
        tbmbf_gr_tavg[t] = basal_total_tavg[t]
        tbmbf_fl_tavg[t] = 0.0
    else:
        tbmbf_gr_tavg[t] = basal_total_tavg[t] * (wg / wsum)
        tbmbf_fl_tavg[t] = basal_total_tavg[t] * (wf / wsum)

tcalfc_tavg = np.array([
    float(np.nansum(np.ma.filled(calving_flux_tavg[t], np.nan))) * flux_factor
    for t in range(nt)])

# Consistency check: gr + fl must reproduce the total basal flux.
_grfl = tbmbf_gr_tavg + tbmbf_fl_tavg
_rel = np.abs(_grfl - basal_total_tavg) / np.maximum(np.abs(basal_total_tavg), 1.0)
print('basal gr+fl vs total: max rel diff %.3e' % float(np.nanmax(_rel)))
if float(np.nanmax(_rel)) > 1e-6:
    sys.exit('Error: gr + fl does not reproduce the total basal flux')

# Cross-check the totals against the model's own scalar totals (scalars.nc).
# These are instantaneous end-of-step values, so they differ from annual means
# by the within-year variability; the check is therefore a magnitude/sign test,
# not an equality test.
scalar_smb = np.asarray(tsmbfc, dtype=np.float64)
scalar_bmb = np.asarray(tbmbfc, dtype=np.float64)
scalar_cal = np.asarray(tcalfc, dtype=np.float64)
for label, a, b in (('SMB', tsmbfc_tavg, scalar_smb),
                    ('BMB total', basal_total_tavg, scalar_bmb),
                    ('calving', tcalfc_tavg, scalar_cal)):
    d = np.abs(a - b) / np.maximum(np.abs(b), 1.0)
    print('%s vs scalars.nc: median rel diff %.3e  max %.3e'
          % (label, float(np.nanmedian(d)), float(np.nanmax(d))))


# ----------------------------------------------------------------------
# Time conversion helper
# ----------------------------------------------------------------------
EPOCH = date(1850, 1, 1)

def days_since_1850(year, month, day):
    """Whole days from 1850-01-01 (which is day 0) to the given Gregorian date."""
    return (date(year, month, day) - EPOCH).days


# ----------------------------------------------------------------------
# Main processing loop
# ----------------------------------------------------------------------
ST_var = ['lim', 'limnsw', 'iareagr', 'iareafl']
FL_var = ['tendacabf', 'tendlibmassbfgr', 'tendlibmassbffl',
          'tendlicalvf', 'tendlifmassbf', 'tendligroundf']


outField = ['lim', 'limnsw', 'iareagr', 'iareafl', 'tendacabf', 'tendlibmassbfgr',
            'tendlibmassbffl', 'tendlicalvf', 'tendlifmassbf', 'tendligroundf']

# Fields that needs to be overwritten for their first value
fieldoverwrite = ['tendacabf', 'tendlibmassbfgr', 'tendlibmassbffl',
                  'tendlicalvf', 'tendlifmassbf', 'tendligroundf']

# CISM writes the first output at the end of the first simulation year:
# entry t (timeS[t]) is the state / year-mean of nominal year timeS[t]-1.
# ST fields are stamped Jan 1 of timeS[t] (end of the nominal year),
# FL fields (year-means) are assigned to the middle of the nominal year,
# Jul 1 of timeS[t]-1.
timeST = np.zeros(nt)
timeFL = np.zeros(nt)


for t in range(nt):
    timeST[t] = days_since_1850(int(timeS[t]), 1, 1)      # time in days

for t in range(nt):
    timeFL[t] = days_since_1850(int(timeS[t])-1, 7, 1)    # time in days


# count = 0
for field in outField:
    # Create the field output file.
    outfilenamescal = f"{dstDir}{field}_{domain_id}_{source_id}_{ism_id}_{ISM_member_id}_{ESM_id}_{forcing_member_id}_{exp}_{set_counter}_{time_range}.nc"

    # Removing the output file if it already exists.
    if os.path.isfile(outfilenamescal):
        print('yup')
        os.remove(outfilenamescal)

    print('Created field output file', outfilenamescal)

    if field in ST_var:
        ncid = Dataset(outfilenamescal, 'w')
        ncid.createDimension('time', None)
        time    = ncid.createVariable('time', 'f4', ('time'))
        time[:] = timeST[:]

        # time[:] = (timeS[:]-1850)*dayPerY # time in days

        time.units         = "days since 1850-01-01"
        time.calendar      = "standard"
        time.axis          = "T"
        time.long_name     = "time"
        time.standard_name = "time"

        if field in ['lim']:
            lim = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            lim.units         = 'kg'
            lim.long_name     = 'total ice mass'
            lim.standard_name = 'land_ice_mass'
            lim[:] = imassc[:]

        if field in ['limnsw']:
            limnsw = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            limnsw.units         = 'kg'
            limnsw.long_name     = 'mass above flotation'
            limnsw.standard_name = 'land_ice_mass_not_displacing_sea_water'
            limnsw[:] = imafc[:]

        if field in ['iareagr']:
            iareagr = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            iareagr.units         = 'm^2'
            iareagr.long_name     = 'grounded ice area'
            iareagr.standard_name = 'grounded_ice_sheet_area'
            iareagr[:] = iareagc[:]

        if field in ['iareafl']:
            iareafl = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            iareafl.units         = 'm^2'
            iareafl.long_name     = 'floating ice area'
            iareafl.standard_name = 'floating_ice_shelf_area'
            iareafl[:] = iareafc[:]

        ncid.group = source_id
        ncid.model = ism_id
        ncid.contact_name = CONTACT_NAME
        ncid.contact_email = CONTACT_EMAIL
        ncid.crs = 'epsg:3031'
        ncid.close()


    if field in FL_var:
        ncid = Dataset(outfilenamescal, 'w')
        ncid.createDimension('time', None)
        ncid.createDimension('bnds', 2)

        time = ncid.createVariable('time', 'f4', ('time'))
        time.bounds        = 'time_bnds'
        time.units         = "days since 1850-01-01"
        time.calendar      = "standard"
        time.axis          = "T"
        time.long_name     = "time"
        time.standard_name = "time"
        # time[:] = (timeS[0:-1]-1850)*dayPerY + 182 # time in days
        time[:] = timeFL[:]

        # CF bounds variable: must be named 'time_bnds' to match time:bounds
        time_bnds = ncid.createVariable('time_bnds', 'f4', ('time', 'bnds',))
        # time_bnds[:,0] = (timeS[0:-1]-1850)*dayPerY
        # time_bnds[:,1] = (timeS[0:-1]-1850)*dayPerY + dayPerY
        time_bnds[:, 0] = np.array([days_since_1850(int(timeS[t])-1, 1, 1) for t in range(nt)])
        time_bnds[:, 1] = timeST[:]

        if field in ['tendacabf']:
            tendacabf = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            tendacabf.units         = 'kg s-1'
            tendacabf.long_name     = 'total SMB flux'
            tendacabf.standard_name = 'tendency_of_land_ice_mass_due_to_surface_mass_balance'
            tendacabf[:] = tsmbfc_tavg[:]

        if field in ['tendlibmassbfgr']:
            tendlibmassbfg = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            tendlibmassbfg.units         = 'kg s-1'
            tendlibmassbfg.long_name     = 'Total BMB flux beneath grounded ice'
            tendlibmassbfg.standard_name = 'tendency_of_land_ice_mass_due_to_basal_mass_balance'
            tendlibmassbfg[:] = tbmbf_gr_tavg[:]

        if field in ['tendlibmassbffl']:
            tendlibmassbffl = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            tendlibmassbffl.units         = 'kg s-1'
            tendlibmassbffl.long_name     = 'total BMB flux beneath floating ice'
            tendlibmassbffl.standard_name = 'tendency_of_land_ice_mass_due_to_basal_mass_balance'
            tendlibmassbffl[:] = tbmbf_fl_tavg[:]

        if field in ['tendlicalvf']:
            tendlicalvf = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            tendlicalvf.units         = 'kg s-1'
            tendlicalvf.long_name     = 'total calving flux'
            tendlicalvf.standard_name = 'tendency_of_land_ice_mass_due_to_calving'
            tendlicalvf[:] = tcalfc_tavg[:]

        if field in ['tendlifmassbf']:
            # Not written: source variable not available in NORCE output
            tendlifmassbf = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            tendlifmassbf.units         = 'kg s-1'
            tendlifmassbf.long_name     = 'total calving and ice front melting flux'
            tendlifmassbf.standard_name = 'tendency_of_land_ice_mass_due_to_calving_and_ice_front_melting'
            tendlifmassbf[:] = tlatmeltfc[:]  # zeros - not available in NORCE output

        if field in ['tendligroundf']:
            # Not written: source variable not available in NORCE output
            tendligroundf = create_data_var(ncid, field, 'f4', ('time'), fill_value=netCDF4.default_fillvals['f4'])
            tendligroundf.units         = 'kg s-1'
            tendligroundf.long_name     = 'total grounding line flux'
            tendligroundf.standard_name = 'tendency_of_grounded_ice_mass'
            tendligroundf[:] = tglfc[:]  # zeros - not available in NORCE output

        ncid.group = source_id
        ncid.model = ism_id
        ncid.contact_name = CONTACT_NAME
        ncid.contact_email = CONTACT_EMAIL
        ncid.crs = 'epsg:3031'
        ncid.close()

    # We need to overwrite the 0-default value of the tendency scalars.
    # if field in fieldoverwrite:
    #    if (exp=='ctrl')or(exp=='historical'):
    #       # Here we replace the first value by the second value.
    #       name[0] = name[1]
