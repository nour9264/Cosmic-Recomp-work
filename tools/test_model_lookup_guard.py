"""Regression tests for null model-lookup handling in generated code."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_model_lookup_guard import apply

CPP = """DEFINE_REX_FUNC(sub_821DF390) {
\tctx.lr = 0x821DF690;
\tsub_821C8178(ctx, base);
\t// addi r11,r27,171
\tctx.r11.s64 = ctx.r27.s64 + 171;
\tif (ctx.cr6.eq) goto loc_821DF81C;
loc_821DF81C:
\treturn;
}
"""


class ModelLookupGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.generated = Path(self.temp.name)
        self.cpp = self.generated / "ben10_recomp.0.cpp"
        self.cpp.write_text(CPP, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_null_lookup_skips_model_setup_via_existing_absent_entry_path(self):
        self.assertEqual(apply(self.generated), 1)
        text = self.cpp.read_text(encoding="utf-8")
        self.assertIn(
            "sub_821C8178(ctx, base);\n"
            "\tif (ctx.r3.u32 == 0) goto loc_821DF81C;\n"
            "\t// addi r11,r27,171",
            text,
        )

    def test_application_is_idempotent(self):
        self.assertEqual(apply(self.generated), 1)
        once = self.cpp.read_bytes()
        self.assertEqual(apply(self.generated), 0)
        self.assertEqual(self.cpp.read_bytes(), once)

    def test_unexpected_target_fails_closed_without_editing(self):
        self.cpp.write_text(CPP.replace("loc_821DF81C:", "loc_821DF82C:"), encoding="utf-8")
        before = self.cpp.read_bytes()
        with self.assertRaises(RuntimeError):
            apply(self.generated)
        self.assertEqual(self.cpp.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
