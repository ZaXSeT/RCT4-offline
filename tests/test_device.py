import io
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import check_device


class DeviceChecks(unittest.TestCase):
    def report(self, abis, page, packages):
        output = io.StringIO()
        answers = ["test", "25", abis, page, packages]
        with patch("sys.argv", ["check_device.py", "-s", "test"]), \
             patch("subprocess.check_output", side_effect=answers), redirect_stdout(output):
            check_device.main()
        return output.getvalue()

    def test_legacy_without_getconf(self):
        result = self.report("armeabi-v7a,armeabi", subprocess.CalledProcessError(127, "getconf"),
                             "package:com.atari.mobile.rct4m\n")
        self.assertIn("page size: unknown", result)
        self.assertIn("ARM 32-bit advertised", result)
        self.assertIn("RCT4M: installed", result)

    def test_64_bit_only_and_unrelated_package(self):
        result = self.report("arm64-v8a", "16384", "package:com.atari.mobile.rct4m.other")
        self.assertIn("page size: 16384", result)
        self.assertIn("No ARM 32-bit ABI", result)
        self.assertIn("RCT4M: absent", result)
