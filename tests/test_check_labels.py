import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import check_labels

try:
    from PIL import Image
except ImportError:
    Image = None


@unittest.skipUnless(Image, "optional Pillow dependency")
class LabelTests(unittest.TestCase):
    def setUp(self):
        self.frame = Image.new("RGB", (1080, 1920))
        self.frame.putpixel((80, 670), (237, 203, 42))
        self.frame.putpixel((870, 675), (191, 200, 215))
        # Synthetic white strokes for two digits, K, one digit and XP.
        for x in (110, 123, 136, 452, 466, 477):
            self.frame.paste("white", (x, 670, x + 4, 680))

    def test_excludes_suffixes_and_detects_one_missing_digit(self):
        self.assertEqual(check_labels.digit_counts(self.frame), ([40, 40], 40))
        self.frame.paste("black", (121, 668, 133, 683))
        self.assertEqual(check_labels.digit_counts(self.frame), ([40, 0], 40))
        self.frame.paste("black", (108, 668, 119, 683))
        self.frame.paste("black", (452, 668, 456, 683))
        self.assertEqual(check_labels.digit_counts(self.frame), ([0, 0], 0))

    def test_wider_balance_checks_third_digit_without_counting_k(self):
        self.frame.paste("white", (149, 670, 153, 680))
        self.assertEqual(check_labels.digit_counts(self.frame), ([40, 40, 40], 40))
        self.frame.paste("black", (135, 668, 146, 683))
        self.assertEqual(check_labels.digit_counts(self.frame), ([40, 40, 0], 40))

    def test_zero_xp_starts_next_to_level_star(self):
        self.frame.paste("black", (395, 668, 526, 683))
        for left in (397, 411, 423):
            self.frame.paste("white", (left, 670, left + 4, 680))
        self.assertEqual(check_labels.digit_counts(self.frame), ([40, 40], 40))

    def test_rejects_wrong_scene_or_geometry(self):
        for image in (Image.new("RGB", (1080, 1920), "white"), self.frame.resize((540, 960))):
            with self.assertRaises(ValueError):
                check_labels.digit_counts(image)
        self.frame.putpixel((870, 675), (0, 0, 0))
        with self.assertRaises(ValueError):
            check_labels.digit_counts(self.frame)

    def test_cli_reports_counts_and_keeps_input_intact(self):
        with tempfile.TemporaryDirectory() as tmp, patch("sys.stdout", io.StringIO()) as output:
            good, lost, bad = (Path(tmp) / name for name in ("good.png", "lost.png", "bad.png"))
            self.frame.save(good)
            original = good.read_bytes()
            self.frame.paste("black", (408, 668, 526, 683))
            self.frame.save(lost)
            bad.write_bytes(b"broken")
            self.assertEqual(check_labels.main([str(lost), str(good)]), 1)
            self.assertIn("XP pixels=0", output.getvalue())
            self.assertIn("coin pixels=[40, 40]", output.getvalue())
            self.assertEqual(check_labels.main(["--coins-only", str(lost)]), 0)
            self.frame.paste("black", (121, 668, 133, 683))
            self.frame.save(lost)
            self.assertEqual(check_labels.main(["--coins-only", str(lost)]), 1)
            self.assertEqual(check_labels.main([str(bad), str(lost)]), 2)
            self.assertEqual(good.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
