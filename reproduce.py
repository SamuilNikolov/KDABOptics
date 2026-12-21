"""Inspect the 13 archived capture presets offline, or record one new bounded take."""
import argparse
import json
from pathlib import Path
import re

import overnight

PRESETS = Path(__file__).resolve().parent / 'docs/metrics/capture_presets.json'

def main():
    presets = json.loads(PRESETS.read_text(encoding='utf8'))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('preset', nargs='?', choices=sorted(presets))
    parser.add_argument('--record', metavar='NEW_TAG', help='Start Unreal with ion streaming and write a new take')
    args = parser.parse_args()
    if args.record is not None:
        if not args.preset or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}', args.record):
            parser.error('choose one preset and a new alphanumeric tag up to 48 characters')
        if (overnight.BASE / args.record).exists():
            parser.error('a run with this tag already exists')
    for key, options in presets.items():
        if args.preset and args.preset != key:
            continue
        arguments = [args.record or key, *options]
        plan = overnight.parse_trial(arguments)
        print(f'{key}  {plan.program}  {plan.active} view(s)  {plan.edge}px  {plan.hz} Hz target  {plan.seconds}s limit')
        if args.preset:
            print(' '.join(options))
        if args.record:
            overnight.run_trial(arguments, scheduled=False)

if __name__ == '__main__':
    main()
