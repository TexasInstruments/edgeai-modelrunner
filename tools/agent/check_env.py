#!/usr/bin/env python3
"""Check the environment for the TI BYOM flow.

Reports the Python version, active environment, whether tidlrunner-cli is
installed, the tidl-tools version this branch expects and the versions that are
installed per device. Optionally checks them against the SDK version on the EVM.

Usage (from the repository root):
    python tools/agent/check_env.py
    python tools/agent/check_env.py --device AM62A --sdk 11.2
    python tools/agent/check_env.py --json

Uses only the Python standard library.
"""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
TIDLRUNNER_DIR = os.path.join(REPO_ROOT, 'edgeai-tidlrunner')
SETUP_SCRIPT = os.path.join(TIDLRUNNER_DIR, 'setup_runner_pc.sh')
TOOLS_BIN = os.path.join(TIDLRUNNER_DIR, 'tools', 'tidl_tools_bundle', 'bin')

RECOMMENDED_PYTHON = (3, 10)

# from edgeai_tidlrunner/rtwrapper/options/enumerations.py (TargetDeviceType)
KNOWN_DEVICES = [
    'AM62A', 'J721E', 'TDA4VM', 'J722S', 'AM67A', 'TDA4VEN', 'TDA4AEN', 'J721S2', 'AM68A',
    'TDA4VL', 'TDA4AL', 'J742S2', 'TDA4VP', 'TDA4AP', 'J784S4', 'AM69A', 'TDA4VH', 'TDA4AH',
    'AM62', 'AM62X', 'AM62D',
]


def run(cmd, cwd=None):
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=20)
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def normalize_version(v):
    """'11.2.16', '11_02_16_00', 'r11.2.16' -> (11, 2, 16). Returns None if unparsable."""
    if not v:
        return None
    nums = [int(n) for n in re.findall(r'\d+', v)]
    if len(nums) < 2:
        return None
    return tuple(nums[:3])  # drop the trailing build number of 11_02_16_00


def version_str(t):
    return '.'.join(str(n) for n in t) if t else None


def expected_tidl_tools_version():
    try:
        with open(SETUP_SCRIPT, encoding='utf-8') as f:
            for line in f:
                m = re.match(r'\s*TIDL_TOOLS_VERSION=\$\{TIDL_TOOLS_VERSION-"?([0-9.]+)"?\}', line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None


def installed_tidl_tools():
    """Return {device: {'default': version, 'available': [versions]}}."""
    result = {}
    if not os.path.isdir(TOOLS_BIN):
        return result
    for device in sorted(os.listdir(TOOLS_BIN)):
        dev_dir = os.path.join(TOOLS_BIN, device)
        if not os.path.isdir(dev_dir):
            continue
        available = sorted(d for d in os.listdir(dev_dir)
                           if re.fullmatch(r'\d+_\d+_\d+_\d+', d) and os.path.isdir(os.path.join(dev_dir, d)))
        default = None
        link = os.path.join(dev_dir, 'tidl_tools')
        if os.path.islink(link):
            target = os.readlink(link)
            m = re.search(r'(\d+_\d+_\d+_\d+)', target)
            default = m.group(1) if m else target
        result[device] = {'default': default, 'available': available}
    return result


def active_env():
    for var in ('VIRTUAL_ENV', 'CONDA_DEFAULT_ENV', 'PYENV_VERSION'):
        value = os.environ.get(var)
        if value and not (var == 'PYENV_VERSION' and value == 'system') \
                and not (var == 'CONDA_DEFAULT_ENV' and value == 'base'):
            return f'{var}={value}'
    if sys.prefix != getattr(sys, 'base_prefix', sys.prefix):
        return f'venv at {sys.prefix}'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--device', help='target device, e.g. AM62A')
    parser.add_argument('--sdk', help='SDK / tidl-tools version on the EVM, e.g. 11.2 or 11.2.16')
    parser.add_argument('--json', action='store_true', help='print machine-readable JSON')
    args = parser.parse_args()

    checks = []  # (item, status, detail) with status in OK, WARN, FAIL, INFO

    py = sys.version_info
    py_ok = (py.major, py.minor) == RECOMMENDED_PYTHON
    checks.append(('python', 'OK' if py_ok else 'WARN',
                   f'{platform.python_version()} ({sys.executable})'
                   + ('' if py_ok else f'; tidlrunner on PC needs {version_str(RECOMMENDED_PYTHON)}')))

    env = active_env()
    checks.append(('environment', 'OK' if env else 'WARN', env or 'no virtual environment active'))
    if env and 'tidlrunner' not in env.lower():
        checks.append(('environment name', 'INFO',
                       'name does not contain "tidlrunner"; make sure this is the tidlrunner environment, '
                       'not the modelhub or modeloptimizer one'))

    cli = shutil.which('tidlrunner-cli')
    checks.append(('tidlrunner-cli', 'OK' if cli else 'FAIL', cli or 'not found; run byom-setup'))

    branch = run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], cwd=REPO_ROOT)
    checks.append(('repo branch', 'INFO', branch or 'unknown'))

    expected = expected_tidl_tools_version()
    checks.append(('expected tidl-tools', 'INFO' if expected else 'WARN',
                   f'{expected} (TIDL_TOOLS_VERSION in setup_runner_pc.sh)' if expected
                   else 'could not read setup_runner_pc.sh'))

    tools = installed_tidl_tools()
    if not tools:
        checks.append(('installed tidl-tools', 'FAIL' if cli else 'WARN',
                       f'none under {os.path.relpath(TOOLS_BIN, REPO_ROOT)}; run the PC setup script'))
    else:
        for device, info in tools.items():
            if args.device and device != args.device:
                continue
            default = info['default']
            status = 'OK'
            detail = f"default {default}; available {', '.join(info['available']) or '-'}"
            if expected and default and normalize_version(default) != normalize_version(expected):
                status = 'WARN'
                detail += f'; differs from this branch ({expected})'
            checks.append((f'tidl-tools {device}', status, detail))

    if args.device:
        if args.device not in KNOWN_DEVICES:
            checks.append(('device', 'FAIL', f'{args.device} is not a known target device: {", ".join(KNOWN_DEVICES)}'))
        elif tools and args.device not in tools:
            checks.append(('device', 'FAIL', f'no tidl-tools installed for {args.device}'))

    if args.sdk:
        sdk = normalize_version(args.sdk)
        ref = None
        if args.device and args.device in tools and tools[args.device]['default']:
            ref = tools[args.device]['default']
        ref = ref or expected
        ref_v = normalize_version(ref)
        if not sdk or not ref_v:
            checks.append(('sdk match', 'WARN', f'cannot compare SDK {args.sdk} with tidl-tools {ref}'))
        elif sdk[:2] != ref_v[:2]:
            checks.append(('sdk match', 'FAIL',
                           f'SDK {version_str(sdk)} vs tidl-tools {version_str(ref_v)}: artifacts will not run. '
                           'Use the matching branch of this repository, or update the SDK / firmware'))
        elif len(sdk) >= 3 and sdk != ref_v[:len(sdk)]:
            checks.append(('sdk match', 'WARN',
                           f'SDK {version_str(sdk)} vs tidl-tools {version_str(ref_v)}: same major.minor, '
                           'different patch; check the edgeai-tidl-tools compatibility table'))
        else:
            checks.append(('sdk match', 'OK', f'SDK {version_str(sdk)} matches tidl-tools {version_str(ref_v)}'))

    if args.json:
        print(json.dumps([{'item': i, 'status': s, 'detail': d} for i, s, d in checks], indent=2))
    else:
        width = max(len(i) for i, _, _ in checks)
        for item, status, detail in checks:
            print(f'[{status:4}] {item:<{width}}  {detail}')

    return 1 if any(s == 'FAIL' for _, s, _ in checks) else 0


if __name__ == '__main__':
    sys.exit(main())
