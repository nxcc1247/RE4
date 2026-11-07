"""Compatibility entry point for the R3 immutable release workflow."""
import sys
from freeze_r3_release import prepare, package
if __name__ == '__main__':
    (package if '--package' in sys.argv else prepare)()
