"""Regression fixtures are synthetic; no firmware or approval is produced."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
S = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(S))
import installer_sdk_verify as sdk

class JSONReviewTests(unittest.TestCase):
    def test_nonfinite_nested_json_rejected(self):
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant), self.assertRaises(ValueError):
                sdk.loads("{\"nested\":[" + constant + "]}")


class HeaderReviewTests(unittest.TestCase):
    def test_header_is_exact_and_duplicate_free(self):
        self.assertTrue(hasattr(sdk, "verify_config_header"), "missing exact header verifier")
        cfg = {"CONFIG_SECURE_BOOT": "y", "CONFIG_OFF": "n", "CONFIG_VALUE": "0xe000"}
        header = "#define CONFIG_SECURE_BOOT 1\n#define CONFIG_VALUE 0xe000\n"
        sdk.verify_config_header(cfg, header)
        for extra in ("#define CONFIG_SECURE_FLASH_ENC_ENABLED 1\n",
                      "#define CONFIG_SECURE_BOOT 1\n", "#define CONFIG_OFF 0\n",
                      "#undef CONFIG_SECURE_BOOT\n", "#define CONFIG_UNKNOWN\n"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                sdk.verify_config_header(cfg, header + extra)



class StagingRaceReviewTests(unittest.TestCase):
    def test_parent_swap_does_not_redirect_publication(self):
        import installer_ota as ota
        from test_ota import synthetic_app, META
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); parent = root / "parent"; parent.mkdir()
            outside = root / "outside"; outside.mkdir()
            app = root / "app"; app.write_bytes(synthetic_app())
            original = ota.make_container
            def swap(*args):
                parent.rename(root / "held")
                parent.symlink_to(outside, target_is_directory=True)
                return original(*args)
            with patch.object(ota, "make_container", side_effect=swap):
                try:
                    ota.stage_ota(app, parent / "candidate", META, 0, {})
                except ValueError:
                    pass
            self.assertFalse((outside / "candidate").exists(), "publication followed swapped parent")

    def test_app_read_uses_held_fd(self):
        import installer_ota as ota
        self.assertTrue(hasattr(ota, "read_app_fd"), "app is not read through a held validated fd")
        from test_ota import synthetic_app
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / "app"; app.write_bytes(synthetic_app())
            other = Path(td) / "other"; other.write_bytes(b"attacker")
            real_fstat = os.fstat
            swapped = False
            def swap(fd):
                nonlocal swapped
                st = real_fstat(fd)
                import stat
                if stat.S_ISREG(st.st_mode) and not swapped:
                    swapped = True
                    app.unlink(); app.symlink_to(other)
                return st
            with patch.object(os, "fstat", side_effect=swap):
                self.assertEqual(ota.read_app_fd(app, 0), synthetic_app())




class SnapshotReviewTests(unittest.TestCase):
    def test_manifest_hash_and_parse_use_the_same_opened_bytes(self):
        # Reuse the complete SDK fixture, then replace the path exactly after the
        # old hash operation. The verified bytes must be the parsed bytes.
        from test_sdk import SDKTests
        helper = SDKTests()
        with tempfile.TemporaryDirectory() as td:
            package, materials, manifest, mp, lock = helper.fixture(sdk, Path(td))
            original_read = sdk.read_bytes
            def swap(path):
                value = original_read(path)
                if Path(path) == mp:
                    changed = dict(manifest); changed["secure_boot_sig_block_size"] = 4096
                    mp.write_text(json.dumps(changed))
                return value
            with patch.object(sdk, "read_bytes", side_effect=swap):
                try:
                    result = sdk.verify(package, mp, lock, materials, S)
                    self.assertEqual(result["_manifest"]["secure_boot_sig_block_size"], 1216)
                    self.assertEqual(json.loads(mp.read_text())["secure_boot_sig_block_size"], 4096)
                except ValueError as exc:
                    self.fail("manifest reopened after hashing: " + str(exc))




class SchemaReviewTests(unittest.TestCase):
    def test_unknown_sdk_manifest_and_lock_fields_rejected(self):
        from test_sdk import SDKTests
        helper = SDKTests()
        with tempfile.TemporaryDirectory() as td:
            package, materials, manifest, mp, lock = helper.fixture(sdk, Path(td))
            changed = manifest | {"unexpected_security_policy": True}
            mp.write_text(json.dumps(changed))
            with self.assertRaises(ValueError):
                sdk.verify(package, mp, lock | {"manifest_sha256": sdk.sha(mp)}, materials, S)
            mp.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                sdk.verify(package, mp, lock | {"unknown": 1}, materials, S)

    def test_inventory_integer_fields_have_exact_types(self):
        from test_sdk import SDKTests
        helper = SDKTests()
        with tempfile.TemporaryDirectory() as td:
            package, materials, manifest, mp, lock = helper.fixture(sdk, Path(td))
            manifest["outputs"]["libbt.a"]["size"] = float(manifest["outputs"]["libbt.a"]["size"])
            mp.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                sdk.verify(package, mp, lock | {"manifest_sha256": sdk.sha(mp)}, materials, S)




class MetadataSchemaReviewTests(unittest.TestCase):
    def test_ota_metadata_rejects_bool_float_and_unknown_fields(self):
        import installer_ota as ota
        from test_ota import synthetic_app, META
        for changed in (META | {"version": [True, 13, 5, 255]},
                        META | {"version": [2.0, 13, 5, 255]},
                        META | {"build_timestamp": True},
                        META | {"unreviewed": 1}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                ota.make_container(synthetic_app(), changed)

class LinkedELFReviewTests(unittest.TestCase):
    def test_real_parser_reads_synthetic_readonly_xtensa_symbol(self):
        import struct
        import installer_identity as identity
        key = bytes(range(32)); address = 0x3f400020
        names = b"\0.shstrtab\0.strtab\0.symtab\0.rodata\0"
        strings = b"\0signature_sodium_public_key_data\0"
        symbols = bytes(16) + struct.pack("<IIIBBH", 1, address, 32, 0x11, 0, 4)
        data = bytearray(bytes(52)); sections = [bytes(40)]
        for name, kind, flags, addr, content, link, info, entsize in (
                (b".shstrtab", 3, 0, 0, names, 0, 0, 0),
                (b".strtab", 3, 0, 0, strings, 0, 0, 0),
                (b".symtab", 2, 0, 0, symbols, 2, 1, 16),
                (b".rodata", 1, 2, address, key, 0, 0, 0)):
            offset = len(data); data.extend(content)
            sections.append(struct.pack("<IIIIIIIIII", names.index(name), kind, flags, addr, offset, len(content), link, info, 1, entsize))
        shoff = len(data); data.extend(b"".join(sections))
        ident = b"\x7fELF\x01\x01\x01" + bytes(9)
        data[:52] = struct.pack("<16sHHIIIIIHHHHHH", ident, 2, 94, 1, 0, 0, shoff, 0, 52, 0, 0, 40, len(sections), 1)
        pin = hashlib.sha256(key).hexdigest()
        self.assertEqual(identity.verify_elf_key(bytes(data), pin), (address, key))
        for bad in (bytes(data).replace(key, b"a"*32), b"not an ELF"):
            with self.assertRaises(ValueError): identity.verify_elf_key(bad, pin)
