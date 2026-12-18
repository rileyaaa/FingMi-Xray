from pathlib import Path
import runpy
import unittest

F=runpy.run_path(str(Path(__file__).with_name("tv-ci-format-pair.py")))
SURFACE="P05_H264_MPV_SURFACE"
TEXTURE="P05_H264_MPV_TEXTURE"
HARDWARE="P05_AV1_MPV_HARDWARE"

class Tests(unittest.TestCase):
    def run_setup(self,case,engine="MPV",fails=False):
        got=[]
        def req(state,msg):
            if not state:raise ValueError(msg)
        def selected(_tv,_vod,_ui,mode):
            got.append(("engine",mode))
            return engine
        def render(_tv,_vod,_ui,out):
            got.append("render")
            if fails:return False
            out("MPV_TEXTURE_SETTING_NORMAL_READBACK")
            return True
        try:
            F["setting_preflight"]({"require":req},{},{"choose":selected},None,case,"MPV",got.append,render=render)
            return got,True
        except ValueError:
            return got,False

    def test_only_new_case_changes_one_output_preference(self):
        a,good=self.run_setup(TEXTURE)
        self.assertTrue(good)
        self.assertEqual(a,[("engine","MPV"),"FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED",
                            "render","MPV_TEXTURE_SETTING_NORMAL_READBACK"])
        self.assertEqual(F["EXPERIMENTS"][SURFACE],F["EXPERIMENTS"][TEXTURE])

    def test_existing_surface_and_av1_hardware_do_not_use_new_behavior(self):
        for case in (SURFACE,HARDWARE):
            a,good=self.run_setup(case)
            self.assertTrue(good)
            self.assertEqual(a,[("engine","MPV"),"FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED"])

    def test_wrong_engine_or_unverified_render_has_no_frame_credit(self):
        self.assertEqual(self.run_setup(TEXTURE,engine="EXO"),([("engine","MPV")],False))
        failed,status=self.run_setup(TEXTURE,fails=True)
        self.assertFalse(status)
        self.assertNotIn("MPV_TEXTURE_SETTING_NORMAL_READBACK",failed)

if __name__=="__main__":unittest.main(verbosity=2)
