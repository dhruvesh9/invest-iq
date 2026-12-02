"""Opt-in integration checks against a separate PostgreSQL test database."""
import argparse
import os
from pathlib import Path
import sys
import unittest

from dotenv import load_dotenv


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file',default='.env.postgres-test',help='Private file with TEST_DATABASE_URL and TEST_DATABASE_URL_UNPOOLED')
    args=parser.parse_args()
    load_dotenv(args.env_file,override=False)
    if not os.getenv('TEST_DATABASE_URL') or not os.getenv('TEST_DATABASE_URL_UNPOOLED'):
        parser.error('Set TEST_DATABASE_URL and TEST_DATABASE_URL_UNPOOLED for an isolated test branch. Tests write demo data; do not use production.')
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
    suite=unittest.defaultTestLoader.loadTestsFromName('test_database.PostgreSQLChecks')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__=='__main__':
    raise SystemExit(main())
