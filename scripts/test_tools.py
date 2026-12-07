"""Tests for unit conversions used by benchmark reporting."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("report", Path(__file__).with_name("report.py"))
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)

class ResourceTests(unittest.TestCase):
    def test_binary_and_decimal_units(self):
        self.assertEqual(report.memory_bytes("1.5MiB"), 1572864)
        self.assertEqual(report.memory_bytes("2 MB"), 2000000)
        self.assertEqual(report.memory_bytes("512B"), 512)

    def test_invalid_unit_is_not_silently_zero(self):
        with self.assertRaises((ValueError, KeyError)):
            report.memory_bytes("unknown")

if __name__ == "__main__":
    unittest.main()
