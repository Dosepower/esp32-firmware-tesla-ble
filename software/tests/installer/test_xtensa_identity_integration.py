"""Real local compiler/elf2image fixture. NOT firmware or official-key approval."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from installer_identity import verify_elf_key, verify_app_key
from installer_ota_verify import verify_app

SOFTWARE=Path(__file__).resolve().parents[2]
DEFAULT_CC=SOFTWARE/".pio/tesla-sdk/tools/tools/xtensa-esp-elf/esp-14.2.0_20260121/xtensa-esp-elf/bin/xtensa-esp32-elf-gcc"
CC=Path(os.environ.get("WARP4_TEST_XTENSA_CC",str(DEFAULT_CC)))
PIO_CORE=Path(os.environ.get("PLATFORMIO_CORE_DIR",str(Path.home()/".platformio")))
ESPTOOL=Path(os.environ.get("WARP4_TEST_ESPTOOL",str(PIO_CORE/"packages/tool-esptoolpy/esptool.py")))

@unittest.skipUnless(CC.is_file() and ESPTOOL.is_file(),"explicit local compiler/esptool fixture required")
class XtensaIdentityIntegration(unittest.TestCase):
    def test_real_linked_readonly_key_survives_offline_elf2image_and_wrong_key_rejected(self):
        # Not an Ed25519 identity, not a Tinkerforge key; no approval is issued.
        key=bytes(range(32))
        pin=hashlib.sha256(key).hexdigest()
        with tempfile.TemporaryDirectory(prefix="warp4-key-fixture-") as td:
            root=Path(td)
            source=root/"key.c"
            source.write_text("const unsigned char signature_sodium_public_key_data[32] = {"+",".join(map(str,key))+"};\nvoid _start(void) { for (;;) {} }\n")
            script=root/"fixture.ld"
            script.write_text("ENTRY(_start) SECTIONS { .rodata 0x3f400020 : { *(.rodata*) } .text 0x400d0020 : { *(.text*) } }\n")
            elf=root/"fixture.elf"
            app=root/"fixture-app.bin"
            compile_run=subprocess.run([str(CC),"-nostdlib","-ffreestanding","-Wl,--build-id=none","-T",str(script),str(source),"-o",str(elf)],text=True,capture_output=True)
            self.assertEqual(compile_run.returncode,0,compile_run.stdout+compile_run.stderr)
            address,linked=verify_elf_key(elf.read_bytes(),pin)
            self.assertEqual(linked,key)
            convert=subprocess.run([sys.executable,"-B",str(ESPTOOL),"--chip","esp32","elf2image","--output",str(app),str(elf)],text=True,capture_output=True)
            self.assertEqual(convert.returncode,0,convert.stdout+convert.stderr)
            verify_app(app.read_bytes())
            self.assertTrue(verify_app_key(app.read_bytes(),address,linked,pin))
            with self.assertRaisesRegex(ValueError,"fingerprint mismatch"):
                verify_elf_key(elf.read_bytes(),"f"*64)
            other=bytes(reversed(key))
            with self.assertRaisesRegex(ValueError,"does not match"):
                verify_app_key(app.read_bytes(),address,other,hashlib.sha256(other).hexdigest())
            source.write_text(source.read_text().replace("const unsigned","unsigned"))
            # Force the same symbol into an allocated WRITE section, not readonly.
            script.write_text("ENTRY(_start) SECTIONS { .data 0x3ffb0000 : { *(.data*) } .text 0x400d0020 : { *(.text*) } }\n")
            writable=subprocess.run([str(CC),"-nostdlib","-ffreestanding","-Wl,--build-id=none","-T",str(script),str(source),"-o",str(elf)],text=True,capture_output=True)
            self.assertEqual(writable.returncode,0,writable.stdout+writable.stderr)
            with self.assertRaisesRegex(ValueError,"allocated readonly"):
                verify_elf_key(elf.read_bytes(),pin)
            print("Real Xtensa ELF/offline esptool app-key fixture passed; SYNTHETIC public bytes only")

