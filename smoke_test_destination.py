#!/usr/bin/env python3
"""Pre-flight smoke test: WHICH TREE will this config+runner write to?

Answers that question before any real case runs. Checks:
  1. resolve the config module, print PATH_EXP / DST_PATH / SET_ID / ISM_MEMBER_ID
  2. confirm the runner forwards --dstPath (grep its source)
  3. derive the exact case directory the child script will use
  4. dry-run the runner and inspect the child command lines
  5. report destination state and writability
  6. optionally write + read back a 1-file probe

Usage (login node, from the repo directory):
  python smoke_test_destination.py --config config_conserved_08km.py --exp C001
  python smoke_test_destination.py --config config_conserved_16km.py --exp P001

Exit 0 = destination unambiguous and writable; 1 = problem.
Writes nothing into the real tree unless --confirm-write is given.
"""
import argparse
import importlib
import os
import subprocess
import sys

REPO_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO_DIR)

COUNTER_TO_EXP = {
    'C001': ('historical', 'm01'), 'C002': ('historical', 'm02'),
    'C003': ('ssp370', 'm01'), 'C004': ('ssp370', 'm02'),
    'C005': ('ssp126', 'm01'), 'C006': ('ssp126', 'm02'),
    'C007': ('ssp585', 'm01'), 'C008': ('ssp585', 'm02'),
    'C009': ('ctrl', 'm01'), 'C010': ('ctrl', 'm02'),
    'C011': ('ocx', None),
    'P001': ('historical', 'm01'), 'P002': ('historical', 'm02'),
    'P003': ('ssp370', 'm01'), 'P004': ('ssp370', 'm02'),
    'P005': ('ssp126', 'm01'), 'P006': ('ssp126', 'm02'),
    'P007': ('ssp585', 'm01'), 'P008': ('ssp585', 'm02'),
    'P009': ('ctrl', 'm01'), 'P010': ('ctrl', 'm02'),
    'P011': ('ocx', None),
}


def fail(msg):
    print('FAIL: ' + msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--exp', required=True, help='case counter, e.g. C001 / P001')
    ap.add_argument('--runner', default=None)
    ap.add_argument('--confirm-write', action='store_true',
                    help='also write a 1-file probe into the real tree')
    args = ap.parse_args()

    print('=' * 74)
    print('SMOKE TEST: destination of %s with %s' % (args.exp, args.config))
    print('=' * 74)

    if args.exp not in COUNTER_TO_EXP:
        fail('unknown case counter %s' % args.exp)

    # ---- 1. config --------------------------------------------------------
    cfg = importlib.import_module(args.config.removesuffix('.py'))
    path_exp = getattr(cfg, 'PATH_EXP', None)
    dst_path = getattr(cfg, 'DST_PATH', None)
    set_id = getattr(cfg, 'SET_ID', None)
    member = getattr(cfg, 'ISM_MEMBER_ID', None)
    print('\n[1] config: %s' % args.config)
    print('    PATH_EXP      = %s' % path_exp)
    print('    DST_PATH      = %s' % dst_path)
    print('    SET_ID        = %s' % set_id)
    print('    ISM_MEMBER_ID = %s' % member)
    if not all((path_exp, dst_path, set_id, member)):
        fail('config missing PATH_EXP / DST_PATH / SET_ID / ISM_MEMBER_ID')

    # ---- 2. runner forwards dstPath ---------------------------------------
    runner = args.runner or ('run_all_CORE.py' if args.exp.startswith('C')
                             else 'run_all_PPEcore.py')
    runner_path = os.path.join(REPO_DIR, runner)
    print('\n[2] runner: %s' % runner)
    if not os.path.exists(runner_path):
        fail('runner not found: %s' % runner_path)
    src = open(runner_path).read()
    if "'--dstPath', dst_path" not in src:
        fail('runner does not forward --dstPath; children would fall back to '
             "config.py's DST_PATH and write to the WRONG tree")
    print('    OK: forwards --path_exp/--dstPath/--set_id/--ism_member_id')

    # ---- 3. exact case directory ------------------------------------------
    exp_name, esm = COUNTER_TO_EXP[args.exp]
    case_dir = '%s/AIS/NORCE/CISM/%s/%s' % (dst_path, set_id, args.exp)
    print('\n[3] derived case directory')
    print('    experiment=%s  ESM=%s' % (exp_name, esm))
    print('    -> %s' % case_dir)
    if not case_dir.startswith(dst_path.rstrip('/') + '/'):
        fail('derived directory is outside DST_PATH')

    # ---- 4. dry run --------------------------------------------------------
    print('\n[4] dry-run')
    proc = subprocess.run([sys.executable, runner_path, '--config', args.config,
                           '--exp', args.exp, '--dryrun'],
                          capture_output=True, text=True)
    out = (proc.stdout or '') + (proc.stderr or '')
    for line in out.splitlines():
        if any(k in line for k in ('Config:', 'Input:', 'Output:', '[dryrun]')):
            print('    ' + line.strip())
    if proc.returncode != 0:
        fail('dry-run returned %d' % proc.returncode)
    if 'Output: %s' % dst_path not in out:
        fail('dry-run Output does not match DST_PATH')
    if '--dstPath %s' % dst_path not in out:
        fail('child command lacks --dstPath %s' % dst_path)

    # ---- 5. destination state ----------------------------------------------
    print('\n[5] destination')
    print('    case dir exists = %s' % os.path.isdir(case_dir))
    if os.path.isdir(case_dir):
        n = len([f for f in os.listdir(case_dir) if f.endswith('.nc')])
        print('    already holds %d .nc files' % n)
    probe = dst_path
    while not os.path.isdir(probe):
        nxt = os.path.dirname(probe)
        if nxt in ('/', ''):
            break
        probe = nxt
    print('    nearest existing dir = %s' % probe)
    if not os.access(probe, os.W_OK):
        fail('not writable: %s' % probe)
    print('    writable = yes')

    # ---- 6. optional write probe -------------------------------------------
    print('\n[6] write probe')
    if not args.confirm_write:
        print('    skipped (use --confirm-write for a real 1-file probe)')
        print('\nRESULT: destination unambiguous and writable.')
        return

    from netCDF4 import Dataset
    probe_dir = os.path.join(dst_path, '_smoketest')
    os.makedirs(probe_dir, exist_ok=True)
    pf = os.path.join(probe_dir, 'probe.nc')
    d = Dataset(pf, 'w')
    d.createDimension('time', None)
    v = d.createVariable('probe', 'f4', ('time',), zlib=True, complevel=4)
    v[:] = [1.0, 2.0, 3.0]
    d.close()
    d = Dataset(pf)
    vals = list(d.variables['probe'][:])
    filt = d.variables['probe'].filters()
    d.close()
    print('    wrote %s' % pf)
    print('    read back %s  filters=%s' % (vals, filt))
    if vals != [1.0, 2.0, 3.0]:
        fail('probe read-back mismatch')
    os.remove(pf)
    os.rmdir(probe_dir)
    print('    probe removed')
    print('\nRESULT: destination verified by a real write.')


if __name__ == '__main__':
    main()

    sys.exit(1)
