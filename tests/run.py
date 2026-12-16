"""Run integration tests without user data, network access, models or personal settings."""
from pathlib import Path
import sys
import unittest

if __name__ == "__main__":
    if not __debug__:
        sys.exit("tests need assertions enabled")
    test_dir = str(Path(__file__).resolve().parent)
    sys.path.insert(0, test_dir)
    tests = unittest.defaultTestLoader.discover(test_dir)
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    sys.exit(0 if result.wasSuccessful() and result.testsRun else 1)
