"""Imported first by every test: the fixtures are 2027 pages.

Without it the tests would follow the calendar and fail from 1 November 2027,
and the daily workflow, which runs them before each scan, would stop there.
"""
import os

os.environ.setdefault('YP_SEASON', '2027')
