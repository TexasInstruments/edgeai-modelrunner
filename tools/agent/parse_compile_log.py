#!/usr/bin/env python3
"""Summarize an edgeai-tidlrunner compile or infer run.

Give it a run directory (the per-model folder under work_dirs, the one that
contains run.log), or any folder above it to summarize every run inside.

It reads:
  - run.log                               errors, warnings, TIDL version summary
  - artifacts/tempDir/graphvizInfo.txt    per-node offload status (NPU or Arm)
  - result.yaml                           num_subgraphs and performance (after infer)

Usage (from the repository root):
    python tools/agent/parse_compile_log.py edgeai-tidlrunner/work_dirs
    python tools/agent/parse_compile_log.py <run_dir> --json
    python tools/agent/parse_compile_log.py <run_dir> --max-items 50

Uses only the Python standard library (PyYAML is used if available).
"""

import argparse
import collections
import glob
import json
import os
import re
import sys

ERROR_PATTERNS = [
    r'\bERROR\b', r'Traceback \(most recent call last\)', r'\bException\b', r'\bAssertionError\b',
    r'\bfailed\b', r'Segmentation fault', r'core dumped', r'VX_ZONE_ERROR',
]
WARNING_PATTERNS = [r'\bWARNING\b', r'not supported by TIDL', r'Unknown input dimension']
IGNORE_PATTERNS = [r'ERROR: 0\b', r'errors?: 0\b']

VERSION_KEYS = ['TIDL Tools Version', 'C7x Firmware Version', 'Runtime Version', 'Model Opset Version']
RESULT_KEYS = ['num_subgraphs', 'num_frames', 'infer_time_core_ms', 'infer_time_invoke_ms',
               'infer_time_subgraph_ms', 'ddr_transfer_mb', 'perfsim_time_ms', 'perfsim_gmacs',
               'perfsim_ddr_transfer_mb']


def read_text(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return None


def load_yaml(path):
    text = read_text(path)
    if text is None:
        return None
    try:
        import yaml
        return yaml.safe_load(text)
    except ImportError:
        # Minimal fallback: flat "key: value" pairs only.
        data = {}
        for line in text.splitlines():
            m = re.match(r'\s*([A-Za-z0-9_:.]+):\s*(\S.*)$', line)
            if m:
                data[m.group(1)] = m.group(2)
        return data
    except Exception:
        return None


def find_key(obj, key):
    """Depth-first search for a key in nested dicts."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            found = find_key(v, key)
            if found is not None:
                return found
    return None


def parse_log(text, max_items):
    lines = text.splitlines()
    err_re = re.compile('|'.join(ERROR_PATTERNS))
    warn_re = re.compile('|'.join(WARNING_PATTERNS))
    ign_re = re.compile('|'.join(IGNORE_PATTERNS), re.IGNORECASE)

    errors, warnings = [], []
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if not s or ign_re.search(s):
            continue
        if err_re.search(s):
            errors.append((i, s[:300]))
        elif warn_re.search(s):
            warnings.append((i, s[:300]))

    versions = {}
    for key in VERSION_KEYS:
        m = re.search(r'\|\s*' + re.escape(key) + r'\s*\|\s*([^|]+?)\s*\|', text)
        if m:
            versions[key] = m.group(1)

    # Rows from the TIDL "not supported" table: | OpType | NodeName | Reason |
    unsupported_rows = []
    for m in re.finditer(r'^\|\s*([A-Za-z0-9_]+)\s*\|\s*(\S[^|]*?)\s*\|\s*([^|]*not supported[^|]*?)\s*\|',
                         text, re.MULTILINE | re.IGNORECASE):
        unsupported_rows.append({'op_type': m.group(1), 'node': m.group(2), 'reason': m.group(3)})

    # Traceback tail is usually the real error
    traceback_tail = None
    idx = text.rfind('Traceback (most recent call last)')
    if idx >= 0:
        tail = [l for l in text[idx:].splitlines() if l.strip()]
        for l in tail[1:]:
            if not l.startswith((' ', '\t')):
                traceback_tail = l.strip()[:300]
                break

    def dedupe(items):
        seen, out = set(), []
        for n, s in items:
            key = re.sub(r'\d+', '#', s)
            if key not in seen:
                seen.add(key)
                out.append({'line': n, 'text': s})
        return out

    errors_d, warnings_d = dedupe(errors), dedupe(warnings)
    return {
        'versions': versions,
        'error_count': len(errors),
        'errors': errors_d[:max_items],
        'warning_count': len(warnings),
        'warnings': warnings_d[:max_items],
        'traceback_last_line': traceback_tail,
        'unsupported_table': unsupported_rows[:max_items],
        'unsupported_table_count': len(unsupported_rows),
    }


def parse_graphviz(path, max_items):
    """graphvizInfo.txt lines: '<id> <node_name> <op_type> ... diagInfo <text>'."""
    text = read_text(path)
    if text is None:
        return None
    nodes = []
    for line in text.splitlines():
        parts = line.strip().split(maxsplit=3)
        if len(parts) < 4 or not parts[0].isdigit():
            continue
        m = re.search(r'diagInfo\s+(.+)$', line)
        diag = m.group(1).strip() if m else ''
        low = diag.lower()
        supported = 'supported' in low and 'unsupported' not in low
        nodes.append({'node': parts[1], 'op_type': parts[2], 'supported': supported, 'diag': diag})

    arm = [n for n in nodes if not n['supported']]
    by_type = collections.Counter(n['op_type'] for n in arm)
    reasons = collections.Counter(n['diag'] for n in arm)
    return {
        'total_nodes': len(nodes),
        'npu_nodes': len(nodes) - len(arm),
        'arm_nodes': len(arm),
        'arm_by_op_type': dict(by_type.most_common()),
        'arm_reasons': [{'reason': r, 'count': c} for r, c in reasons.most_common(max_items)],
        'arm_nodes_list': [{k: n[k] for k in ('node', 'op_type', 'diag')} for n in arm[:max_items]],
    }


def count_subgraph_files(run_dir):
    files = glob.glob(os.path.join(run_dir, '**', 'tempDir', 'subgraph*_net*.bin'), recursive=True)
    ids = set()
    for f in files:
        m = re.search(r'subgraph_?(\d+)', os.path.basename(f))
        if m:
            ids.add(m.group(1))
    return len(ids) if ids else None


def summarize(run_dir, max_items):
    s = {'run_dir': run_dir}
    log_path = os.path.join(run_dir, 'run.log')
    log = read_text(log_path)
    s['run_log'] = parse_log(log, max_items) if log is not None else None

    gv = (glob.glob(os.path.join(run_dir, 'artifacts', 'tempDir', 'graphvizInfo.txt'))
          or glob.glob(os.path.join(run_dir, '*', 'artifacts', 'tempDir', 'graphvizInfo.txt')))
    s['offload'] = parse_graphviz(gv[0], max_items) if gv else None

    result = load_yaml(os.path.join(run_dir, 'result.yaml'))
    perf = {}
    if result:
        for k in RESULT_KEYS:
            v = find_key(result, k)
            if v is not None:
                perf[k] = v
    s['result'] = perf or None

    num_sg = perf.get('num_subgraphs') if perf else None
    s['num_subgraphs'] = num_sg if num_sg is not None else count_subgraph_files(run_dir)
    s['num_subgraphs_source'] = 'result.yaml' if num_sg is not None else (
        'artifacts/tempDir files' if s['num_subgraphs'] is not None else None)

    s['param_yaml'] = os.path.exists(os.path.join(run_dir, 'param.yaml'))
    html = glob.glob(os.path.join(run_dir, 'inspect', 'modelinspector.html'))
    s['inspector_html'] = html[0] if html else None

    # Verdict
    issues = []
    rl = s['run_log']
    if rl is None:
        issues.append('no run.log found')
    elif rl['traceback_last_line'] or (rl['error_count'] and not s['param_yaml']):
        issues.append('run failed or reported errors')
    if not s['param_yaml']:
        issues.append('param.yaml missing: compile did not complete')
    try:
        n = int(float(s['num_subgraphs'])) if s['num_subgraphs'] is not None else None
    except (TypeError, ValueError):
        n = None
    if n is not None and n > 16:
        issues.append(f'{n} subgraphs: layers beyond the 16th subgraph are not accelerated')
    elif n is not None and n > 4:
        issues.append(f'{n} subgraphs: expect a slowdown; look at arm_by_op_type')
    if s['offload'] and s['offload']['arm_nodes']:
        issues.append(f"{s['offload']['arm_nodes']} of {s['offload']['total_nodes']} nodes not on the NPU")
    s['issues'] = issues
    s['status'] = 'FAIL' if any('failed' in i or 'missing' in i or 'no run.log' in i for i in issues) \
        else ('WARN' if issues else 'OK')
    return s


def find_run_dirs(path):
    if os.path.isfile(os.path.join(path, 'run.log')):
        return [path]
    dirs = sorted({os.path.dirname(p) for p in glob.glob(os.path.join(path, '**', 'run.log'), recursive=True)})
    return dirs


def print_text(s):
    print(f"=== {s['run_dir']}")
    print(f"status: {s['status']}")
    for i in s['issues']:
        print(f'  - {i}')
    rl = s['run_log']
    if rl:
        if rl['versions']:
            print('versions: ' + ', '.join(f'{k}={v}' for k, v in rl['versions'].items()))
        if rl['traceback_last_line']:
            print(f"traceback: {rl['traceback_last_line']}")
        print(f"errors: {rl['error_count']}  warnings: {rl['warning_count']}")
        for e in rl['errors']:
            print(f"  E L{e['line']}: {e['text']}")
        for w in rl['warnings'][:10]:
            print(f"  W L{w['line']}: {w['text']}")
    print(f"subgraphs: {s['num_subgraphs']} (from {s['num_subgraphs_source']})")
    off = s['offload']
    if off:
        print(f"nodes: {off['total_nodes']} total, {off['npu_nodes']} on NPU, {off['arm_nodes']} on Arm")
        if off['arm_by_op_type']:
            print('  on Arm by op type: ' + ', '.join(f'{k} x{v}' for k, v in off['arm_by_op_type'].items()))
        for r in off['arm_reasons']:
            print(f"  reason x{r['count']}: {r['reason']}")
    elif rl and rl['unsupported_table']:
        print('unsupported layers (from log):')
        for r in rl['unsupported_table']:
            print(f"  {r['op_type']} {r['node']}: {r['reason']}")
    if s['result']:
        print('result: ' + ', '.join(f'{k}={v}' for k, v in s['result'].items()))
    if s['inspector_html']:
        print(f"inspector: {s['inspector_html']}")
    print()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('path', help='run directory, or a folder such as work_dirs that contains run directories')
    parser.add_argument('--json', action='store_true', help='print machine-readable JSON')
    parser.add_argument('--max-items', type=int, default=20, help='max errors, warnings or nodes to list (default 20)')
    args = parser.parse_args()

    if not os.path.isdir(args.path):
        print(f'ERROR: not a directory: {args.path}', file=sys.stderr)
        return 2
    run_dirs = find_run_dirs(args.path)
    if not run_dirs:
        print(f'ERROR: no run.log found under {args.path}', file=sys.stderr)
        return 2

    summaries = [summarize(d, args.max_items) for d in run_dirs]
    if args.json:
        print(json.dumps(summaries, indent=2, default=str))
    else:
        for s in summaries:
            print_text(s)
    return 1 if any(s['status'] == 'FAIL' for s in summaries) else 0


if __name__ == '__main__':
    sys.exit(main())
