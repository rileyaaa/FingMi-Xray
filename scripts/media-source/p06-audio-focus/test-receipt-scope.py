"""New normal EXO job must not report as L05 or share a signer selection."""
from contextlib import redirect_stderr,redirect_stdout
import io
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

SOURCES=Path(__file__).resolve().parent.parent
CI=runpy.run_path(str(SOURCES/'tv-ci-receipt.py'))
LANES=runpy.run_path(str(SOURCES/'tv-ci-lane.py'))
ID=dict(run='200500',attempt='1',job='android-test',source='1'*40)
MODES=(('tv-live-channel-journey','l05_channel',60,'LIVE_CHANNEL_JOURNEY','L05_CHANNEL_JOURNEY'),
       ('tv-exo-audio-focus','p06_audio_focus',61,'EXO_AUDIO_FOCUS','P06_AUDIO_FOCUS'))

class Scopes(unittest.TestCase):
    def test_distinct_marker_labels_single_abi_and_exact_case(self):
        for mode,option,v,label,case in MODES:
            with self.subTest(mode=mode),TemporaryDirectory(prefix='593-audio-scope-') as folder:
                p=Path(folder);(p/'.ac').mkdir();(p/'.ac/fingmi593-tv-test').write_text('mode=full\nscope='+mode+'\nrun=20261220t023000z-01\n')
                known=io.StringIO()
                with redirect_stderr(known),redirect_stdout(known):self.assertEqual(LANES['select_mode'](p,record=True),'full')
                self.assertIn('TV_TEST_ARM64_'+label,known.getvalue())
                self.assertEqual(LANES['tv_live_channel_journey'](p),v==60)
                self.assertEqual(LANES['tv_exo_audio_focus'](p),v==61)
                self.assertTrue(LANES['tv_stock_with_helper_pack'](p));self.assertFalse(LANES['xray_probe'](p))
                r=CI['Receipt'](p/'state',ID);r.start(regression=True,**{option:True})
                row=r.load();self.assertEqual(row['v'],v);self.assertEqual(row['suite'],'TV593_ANDROID11_STOCK_ARM64_'+label)
                self.assertEqual(CI['completed_label'](row),'VERIFIED_TV_ARM64_'+label)
                self.assertEqual(CI['expected_abis'](v),('arm64-v8a',));self.assertEqual(CI['case_order'](v),(case,))
                row['suite']=CI['suite_for'](60 if v==61 else 61)
                with self.assertRaises(ValueError):CI['encode'](row)

    def test_cross_scope_same_artifact_illegal(self):
        with TemporaryDirectory(prefix='593-double-scope-') as folder:
            p=Path(folder)/'new'
            with self.assertRaises(ValueError):CI['Receipt'](p,ID).start(regression=True,l05_channel=True,p06_audio_focus=True)
            self.assertFalse(p.exists())

if __name__=='__main__':unittest.main(verbosity=2)
