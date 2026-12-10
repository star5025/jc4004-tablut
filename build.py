# -*- coding: utf-8 -*-
"""Concatenate src/*.py in filename order into Team28.py, the submission file.

Usage: python build.py

Concatenation rules
  - modules never import each other; they share one global namespace
  - the numeric prefix sets the order: 00 constants -> 10 board -> 20 rules
    -> 30 eval -> 40 search -> 50 policy -> 90 interface
"""
import glob
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(HERE, 'src')
OUT = os.path.join(HERE, 'Team28.py')


def main():
    files = sorted(glob.glob(os.path.join(SRC_DIR, '*.py')))
    if not files:
        print('no .py files under src/')
        return 1

    parts = []
    for path in files:
        with open(path, encoding='utf-8') as fh:
            parts.append(fh.read().rstrip() + '\n')
    code = '\n\n'.join(parts)

    with open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(code)

    digest = hashlib.sha1(code.encode('utf-8')).hexdigest()[:12]
    print('built  %s' % OUT)
    print('       modules %d   lines %d   sha1 %s'
          % (len(files), code.count('\n'), digest))
    for path in files:
        print('       + %-16s %5d lines'
              % (os.path.basename(path), sum(1 for _ in open(path, encoding='utf-8'))))
    print('\nrequired next: python tools\\verify_rules.py 200 60')
    return 0


if __name__ == '__main__':
    sys.exit(main())
