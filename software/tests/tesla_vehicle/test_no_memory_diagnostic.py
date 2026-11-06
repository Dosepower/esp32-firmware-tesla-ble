"""R6 regression: no memory-phase lab diagnostic in the production Tesla module/build."""
from pathlib import Path
import re, unittest
S = Path(__file__).resolve().parents[2]
class NoMemoryDiagnostic(unittest.TestCase):
    def test_production_envs_do_not_enable_memory_phases(self):
        for ini in sorted(S.glob('*.ini')):
            self.assertNotIn('WARP_TESLA_MEMORY_PHASES', ini.read_text(), ini.name)
    def test_module_has_no_memory_endpoint_or_sampling(self):
        for p in sorted((S / 'src/modules/tesla_vehicle').rglob('*')):
            if p.is_file():
                text = p.read_text(errors='ignore')
                for token in ('/bluetooth/memory', 'bluetooth_memory', 'WARP_TESLA_MEMORY_PHASES'):
                    self.assertNotIn(token, text, f'{p.name}: {token}')
        self.assertFalse((S / 'src/modules/tesla_vehicle/bluetooth_memory.h').exists())
if __name__ == '__main__': unittest.main()
