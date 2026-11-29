#!/usr/bin/env python3
"""Bulk runner for the API-control experiments (parallel, resumable).

The sequential `pilot_contamination.py run` takes ~15 s per call through the
relay, which makes a 900-call null calibration take hours. This runner issues
the same prompts through the same ApiBackend, but with a thread pool, and
appends records in exactly the schema the analysis step expects, so
`pilot_contamination.py analyze --tag ...` works unchanged.

Usage:
    python run_bulk.py --tag gpt_terra --models gpt-6.1-terra --workers 8
    python run_bulk.py --tag gemini_argon --models gemini-4-argon --workers 8
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from pathlib import Path

ROOT = Path(r'E:\论文')
sys.path.insert(0, str(ROOT / 'experiment' / 'scripts'))

import common as C          # noqa: E402
import pilot_contamination as P  # noqa: E402

FORMS = ['orig', 'rename', 'swap', 'paraphrase', 'distractor', 'table',
         'perm', 'rrename', 'both']


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', required=True)
    ap.add_argument('--models', nargs='+', required=True)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--items', type=int, default=100)
    ap.add_argument('--max-tokens', type=int, default=24,
                    help='visible-output cap; thinking models need a larger budget')
    ap.add_argument('--forms', nargs='*', default=FORMS)
    args = ap.parse_args()

    payload = json.loads(P.ITEMS_PATH.read_text(encoding='utf-8'))
    items = payload['items'][: args.items]
    out = C.RESULTS / f'contam_{args.tag}.jsonl'
    out.parent.mkdir(parents=True, exist_ok=True)
    done = C.done_keys(out, 'model', 'condition', 'form', 'iid')
    key = C.load_key()

    tasks = [
        (model, 'clean', form, it)
        for model in args.models
        for form in args.forms
        for it in items
        if (model, 'clean', form, it['iid']) not in done
    ]
    print(f'{args.tag}: {len(tasks)} calls to run '
          f'({len(args.models)} models x {len(args.forms)} forms x {len(items)} items)',
          flush=True)

    lock = threading.Lock()
    written = [0]
    failed = [0]

    def work(task):
        model, cond, form, it = task
        messages = P.build_prompt(it, form, cond)
        backend = C.ApiBackend(key, model, base_url=C.load_base_url(),
                               temperature=0.0, max_tokens=args.max_tokens)
        try:
            raw, usage = backend.chat(messages)
        except Exception as exc:                      # keep the run alive
            return task, None, str(exc)
        ans = P.extract_number(raw)
        rec = dict(iid=it['iid'], model=model, condition=cond, form=form,
                   answer=ans, gold=it['gold'], success=(ans == it['gold']),
                   tokens=usage.get('total_tokens', 0))
        return task, rec, None

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for task, rec, err in pool.map(work, tasks):
            model, _cond, form, it = task
            with lock:
                if rec is not None:
                    C.append_jsonl(out, rec)
                    written[0] += 1
                    if written[0] % 50 == 0:
                        print(f'  {written[0]}/{len(tasks)} written, {failed[0]} failed',
                              flush=True)
                else:
                    failed[0] += 1
                    print(f'  FAIL {model}/{form}/{it["iid"]}: {err[:120]}', flush=True)

    print(f'done: {written[0]} written, {failed[0]} failed -> {out}', flush=True)


if __name__ == '__main__':
    main()
