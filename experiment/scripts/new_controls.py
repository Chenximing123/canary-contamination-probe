#!/usr/bin/env python3
"""Family statistics for the new relay controls (terra / argon).

Same statistic as paper_tables.py: per-item mean drop over a form family,
with a percentile bootstrap over items (4000 draws, seed 7).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r'E:\论文')
sys.path.insert(0, str(ROOT / 'experiment' / 'scripts'))
import common as C  # noqa: E402

F_Q = ['rename', 'paraphrase', 'table']
F_E = ['perm', 'rrename', 'both']
TAGS = [('DeepSeek-Chat', 'pilot3', 'pilot3b'),
        ('Qwen-Plus', 'qwen_null', 'qwen_null'),
        ('GPT-6.1-Terra', 'gpt_terra', 'gpt_terra'),
        ('Gemini-4-Hydrogen', 'gemini_hydrogen', 'gemini_hydrogen')]


def load(tag):
    p = C.RESULTS / f'contam_{tag}.jsonl'
    by = {}
    if not p.exists():
        return by
    for line in p.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        by.setdefault(r['iid'], {})[r['form']] = r['success']
    return by


def family(by, forms):
    vals = []
    for d in by.values():
        if 'orig' not in d:
            continue
        fs = [f for f in forms if f in d]
        if fs:
            vals.append(sum(float(d['orig']) - float(d[f]) for f in fs) / len(fs))
    if not vals:
        return None
    lo, hi = C.bootstrap_ci(vals)
    return C.mean(vals), lo, hi


def acc(by, form='orig'):
    v = [1.0 if d[form] else 0.0 for d in by.values() if form in d]
    return C.mean(v) if v else float('nan'), len(v)


def main():
    print('%-18s %6s %8s %10s %10s %10s' % ('model', 'n', 'orig acc', 'Q level', 'E level', 'swap'))
    for name, tq, te in TAGS:
        by_q, by_e = load(tq), load(te)
        aq, n = acc(by_q)
        fq, fe, sw = family(by_q, F_Q), family(by_e, F_E), family(by_q, ['swap'])
        def fmt(f):
            return '  --  ' if not f else '%+6.1f [%+5.1f,%+5.1f]' % (100 * f[0], 100 * f[1], 100 * f[2])
        print('%-18s %6d %7.0f%% %14s %14s %14s' % (name, n, 100 * aq, fmt(fq), fmt(fe), fmt(sw)))


if __name__ == '__main__':
    main()
