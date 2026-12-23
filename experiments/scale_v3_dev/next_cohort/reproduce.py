"""Replay the archived material builder in a clean output directory and compare the entire lock."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
import freeze
import prepare

def main(cache):
    original=Path(__file__).resolve().parent
    expected=(original/'materials.lock.json').read_bytes()
    with TemporaryDirectory() as scratch:
        place=Path(scratch)
        for name in ('freeze.py','prepare.py'):
            copyfile(original/name,place/name)
        freeze.HERE=place
        freeze.main()
        prepare.HERE=place
        prepare.main(cache)
        if (place/'materials.lock.json').read_bytes()!=expected:
            raise ValueError('Full source replay differs from registered cohort')
    print('Verified a clean replay of 18 tasks and the original material manifest.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache',type=Path,nargs='?',default=prepare.DEFAULT)
    main(p.parse_args().cache)
