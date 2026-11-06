import configparser
import json
import os
from pathlib import Path
import runpy
import sys
import types
import unittest
from unittest.mock import patch
S = Path(__file__).resolve().parents[2]
class SignatureTests(unittest.TestCase):
    def prepare(self, metadata):
        generated = {}
        util = types.ModuleType("software.util")
        util.write_generated_file = lambda p, s: generated.update({p:s})
        tf = types.ModuleType("tinkerforge_util")
        tf.create_parent_module = lambda *a: None
        software = types.ModuleType("software"); software.util = util
        # Synthetic public bytes test only; never a Tinkerforge key.
        class ReadFixture(configparser.ConfigParser):
            def read(self, *a, **k):
                self.read_dict({"preset:fixture-verifier": {"publisher":"SYNTHETIC TEST PUBLISHER", "sodium_public_key_path":"fixture-public.json"}})
        from unittest.mock import mock_open
        with patch.dict(sys.modules, {"tinkerforge_util":tf, "software":software}), patch.dict(os.environ, {"PLATFORMIO_METADATA":json.dumps(metadata)}), patch("configparser.ConfigParser", ReadFixture), patch("builtins.open", mock_open(read_data=json.dumps({"sodium_public_key":"12"*32}))):
            runpy.run_path(str(S / "src/modules/firmware_update/prepare.py"))
        return generated
    # Official Tinkerforge warp4-2.13.6 (afa5c782) signature semantics; sha256 of the official blobs.
    OFFICIAL = {'src/modules/firmware_update/firmware_update.cpp': '25c610df54109d56bdf81f91e2d0b5e44bd1e3e56996b8421253884b3961e098', 'src/modules/firmware_update/prepare.py': '00facfd6bdc4ef91e785c04f41102806f85c94a07e0f3d4baebd3eac43003d0f'}
    def test_update_verifier_sources_are_official_bytes(self):
        import hashlib
        for rel, digest in self.OFFICIAL.items():
            self.assertEqual(hashlib.sha256((S / rel).read_bytes()).hexdigest(), digest, rel + " differs from official")
    def test_unsigned_custom_build_embeds_no_key_and_no_publisher(self):
        out = self.prepare({"signature_preset": ""})
        self.assertIn("#define signature_sodium_public_key_length 0\n", out["generated/signature_verify.h"])
        self.assertIn('const char *signature_publisher = "";', out["generated/signature_verify.cpp"])
        self.assertNotIn("0x", out["generated/signature_verify.cpp"])
    def test_signed_preset_embeds_exact_publisher_and_32_byte_key(self):
        out = self.prepare({"signature_preset": "fixture-verifier"})
        self.assertIn("#define signature_sodium_public_key_length 32\n", out["generated/signature_verify.h"])
        self.assertIn('const char *signature_publisher = "SYNTHETIC TEST PUBLISHER";', out["generated/signature_verify.cpp"])
        self.assertEqual(out["generated/signature_verify.cpp"].count("0x12"), 32)
    def test_unknown_signing_preset_fails_closed_with_diagnostic(self):
        import io
        output = io.StringIO()
        with patch("sys.stdout", output):
            with self.assertRaises(SystemExit): self.prepare({"signature_preset": "missing-verifier"})
        self.assertIn("Preset missing-verifier is unknown", output.getvalue())
    def test_custom_verifier_field_cannot_inject_a_key_into_unsigned_build(self):
        # Regression guard for the removed custom verifier path: unknown metadata must not embed any key.
        self.assertEqual(self.prepare({"signature_preset": "", "signature_verify_preset": "fixture-verifier"}),
                         self.prepare({"signature_preset": ""}))
    def test_build_does_not_transport_a_custom_verifier_option(self):
        self.assertNotIn("signature_verify_preset", (S / "pio_hooks.py").read_text())
        for ini in sorted(S.glob("*.ini")):
            self.assertNotIn("custom_signature_verify_preset", ini.read_text(), ini.name)
    def test_unsigned_builds_are_marked_unsigned(self):
        text = (S / "pio_hooks.py").read_text()
        self.assertIn("build_lines.append('#define BUILD_IS_SIGNED() {}'.format(\"1\" if len(signature_preset) > 0 else \"0\"))", text)
        self.assertIn("\"-UNSIGNED\" if len(signature_preset) == 0 else \"\",", text)
    def test_default_metadata_has_no_new_field_without_opt_in(self):
        import ast
        tree = ast.parse((S / "pio_hooks.py").read_text())
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
        expression = next(n.value for n in main.body if isinstance(n, ast.Assign) and any(isinstance(t,ast.Name) and t.id == "metadata" for t in n.targets))
        scope = {name:"fixture" for name in ("product_id","firmware_basename","secure_boot","branding_mod_path","firmware_info_product_id","firmware_info_product_name")}
        scope.update(os=os, json=json, env=types.SimpleNamespace(subst=lambda value: value), signature_preset="", signature_verify_preset=None, split_esptool_ota=True, frontend_modules=[], options_dict={}, version=["2","13","5","255"], build_timestamp=0)
        metadata = json.loads(eval(compile(ast.Expression(expression), "metadata-only", "eval"), scope))
        self.assertNotIn("signature_verify_preset", metadata, "existing targets must retain exact metadata defaults")
    def test_authentic_key_gate_missing_by_default(self):
        path = S / "installer_identity.py"
        self.assertTrue(path.exists(), "authentic official public-key gate missing")
        import importlib.util
        spec = importlib.util.spec_from_file_location("installer_identity", path)
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        with self.assertRaisesRegex(ValueError, "OFFICIAL_WARP_PUBLIC_KEY_ANCHOR_MISSING"):
            m.verify_identity(S)
if __name__ == "__main__": unittest.main()
