"""The skill raises list prices by the month, so the tests run on a fixed day: the month of the sample price list."""
import os

os.environ.setdefault("FOREFRONT_TODAY", "2026-10-15")
