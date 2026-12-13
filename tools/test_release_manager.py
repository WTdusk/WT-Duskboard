import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from release_manager import cleanup,retention_plan,version_ticks,version_string,vst_version

class ReleasePolicyTests(unittest.TestCase):
    def setUp(self):
        self.parent=(Path(__file__).resolve().parents[1]/'build/release-policy-tests').resolve()
        self.parent.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=self.parent)
        self.root=Path(self.temp.name)
    def tearDown(self):
        self.assertTrue(self.root.resolve().is_relative_to(self.parent))
        self.temp.cleanup()
    def releases(self,*versions):
        for version in versions:(self.root/f'WT-Duskboard-{version}').mkdir()
    def validated(self,version):
        folder=self.root/f'WT-Duskboard-{version}';folder.mkdir(exist_ok=True)
        (folder/'artifact').write_bytes(b'verified')
        (folder/'release.json').write_text(json.dumps({'version':version,'validated':True,'files':{'artifact':hashlib.sha256(b'verified').hexdigest()}}))
    def test_legacy_migration(self):
        self.assertEqual(version_ticks('0.5.1'),51);self.assertEqual(version_ticks('0.5.0'),50)
        self.assertEqual(version_string(52),'0.52')
    def test_sdk_manifest_trailing_commas(self):
        self.assertEqual(vst_version('{\n "Version": "0.52",\n "Flags": {"Unicode": true,},\n}'),'0.52')
    def test_missing_sdk_version(self):
        with self.assertRaises(ValueError):vst_version('{"Name":"Pedal Lab"}')
    def test_one_hundredth(self):
        self.assertEqual(version_string(version_ticks('0.59')+1),'0.60')
        self.assertEqual(version_string(version_ticks('0.99')+1),'1.00')
    def test_same_band_keeps_latest(self):
        self.releases('0.50','0.52','0.53');self.validated('0.53')
        keep,removed=cleanup(self.root,'0.53')
        self.assertEqual([p.name for p in keep],['WT-Duskboard-0.53'])
        self.assertFalse((self.root/'WT-Duskboard-0.50').exists());self.assertEqual(len(removed),2)
    def test_band_boundary_keeps_previous_final(self):
        self.releases('0.58','0.59','0.60');self.validated('0.60')
        keep,_=cleanup(self.root,'0.60')
        self.assertEqual({p.name for p in keep},{'WT-Duskboard-0.59','WT-Duskboard-0.60'})
    def test_earlier_bands_keep_final_only(self):
        self.releases('0.1.0','0.1.1','0.4.0','0.5.0','0.5.1','0.52');self.validated('0.52')
        keep,_=cleanup(self.root,'0.52')
        self.assertEqual({p.name for p in keep},{'WT-Duskboard-0.1.1','WT-Duskboard-0.4.0','WT-Duskboard-0.52'})
    def test_failed_validation_preserves_everything(self):
        self.releases('0.52','0.53');self.validated('0.53');(self.root/'WT-Duskboard-0.53/artifact').write_bytes(b'corrupt')
        with self.assertRaises(ValueError):cleanup(self.root,'0.53')
        self.assertTrue((self.root/'WT-Duskboard-0.52').exists())
    def test_unknown_directory_is_preserved(self):
        self.releases('0.52','0.53');(self.root/'my-notes').mkdir();self.validated('0.53')
        cleanup(self.root,'0.53');self.assertTrue((self.root/'my-notes').exists())
    def test_newer_release_cannot_be_removed(self):
        self.releases('0.53','0.60');self.validated('0.53')
        with self.assertRaises(ValueError):cleanup(self.root,'0.53')
        self.assertTrue((self.root/'WT-Duskboard-0.60').exists())
    def test_manifest_cannot_escape_current_release(self):
        self.releases('0.52','0.53');self.validated('0.53')
        manifest=self.root/'WT-Duskboard-0.53/release.json';data=json.loads(manifest.read_text())
        data['files']={'../outside':hashlib.sha256(b'verified').hexdigest()};manifest.write_text(json.dumps(data))
        with self.assertRaises(ValueError):cleanup(self.root,'0.53')
        self.assertTrue((self.root/'WT-Duskboard-0.52').exists())

if __name__=='__main__':unittest.main()
