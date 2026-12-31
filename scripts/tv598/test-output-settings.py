#!/usr/bin/env python3
"""Current 598 activity/settings methods with pinned inert historical fixtures."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
name='test-tv-output-preference-ownership.py'
raw=(REF/'scripts/media-source'/name).read_bytes()
assert hashlib.sha256(raw).hexdigest()=='544cf3c95da2e291cc41313317f63c09d3a37abd3eb47c6579038bd5371c357e'
s=raw.decode()
def replace(before,after):
 global s
 assert s.count(before)==1,before
 s=s.replace(before,after)
# Extend inert Android/capability doubles only; source and inherited assertions stay exact.
replace('  static class RuntimeModule{', '  static class MpvLibrary{static boolean isAvailable(){return true;}}\n  static class RuntimeModule{')
replace('Object getLayoutInflater(){return this;}','Object getLayoutInflater(){return this;} String getString(int id){return "Texture explanation";}')
replace('player_motion_restart=9;', 'player_motion_restart=9,tv_mpv_texture_required=10;')
replace('void requestFocus(){}', 'void setContentDescription(String ignored){}void requestFocus(){}')
replace('static boolean isVulkanSupported(){return hardware;}', 'static boolean isVulkanSupported(){return hardware;}static boolean isVulkanOutputSupported(){return false;}')
replace('static boolean supportsVulkan(boolean ignored){return false;}', 'static boolean supportsVulkan(boolean ignored){return false;}static boolean supportsDirectVideoOutput(){return false;}')
replace('    System.out.println("TV_OUTPUT_PREFERENCE_LOCAL ', '''    check("mpv_texture_does_not_rewrite_exo_surface",()->{var a=open(1,false,false);int w=Prefers.writes;a.mBinding.render.performClick();return OutputSetting.getRender()==0&&w==Prefers.writes&&a.mBinding.renderText.text.equals("Texture");});
    check("mpv_texture_does_not_rewrite_exo_texture",()->{var a=open(1,false,false);OutputSetting.putRender(1);a.onResume();int w=Prefers.writes;a.mBinding.render.performClick();return OutputSetting.getRender()==1&&w==Prefers.writes;});
    check("back_to_exo_reports_stored_surface",()->{var a=open(1,false,false);a.mBinding.render.performClick();PlayerSetting.putEngine(0);a.onResume();return OutputSetting.getRender()==0&&a.mBinding.renderText.text.equals("SURFACE");});
    check("direct_output_not_offered_or_written",()->{var a=open(1,true,false);int w=Prefers.writes;a.mBinding.mpvDirectVideoOutput.performClick();return !a.mBinding.mpvDirectVideoOutput.isShown()&&!OutputSetting.isMpvDirectVideoOutput()&&w==Prefers.writes;});
    check("hardware_vulkan_does_not_claim_backend_motion",()->{var a=open(1,true,false);int w=Prefers.writes;a.mBinding.motion.performClick();return !a.mBinding.motion.isShown()&&!a.mBinding.mpvVulkan.isShown()&&OutputSetting.getMotion()==0&&w==Prefers.writes;});
    System.out.println("TV_OUTPUT_PREFERENCE_LOCAL ''')
paths=['app/src/leanback/java/com/fongmi/android/tv/ui/activity/SettingOutputActivity.java','app/src/main/java/com/fongmi/android/tv/setting/OutputSetting.java','app/src/main/java/com/fongmi/android/tv/setting/PlayerSetting.java','app/src/leanback/res/layout/activity_setting_output.xml']
with tempfile.TemporaryDirectory(prefix='tv598-output-settings-') as folder:
 stage=Path(folder)
 for relative in paths:
  source=ROOT/'tv/overrides'/relative
  if not source.exists():source=ROOT/relative
  p=stage/relative;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(source.read_bytes())
 runner=stage/'scripts/media-source'/name;runner.parent.mkdir(parents=True);runner.write_text(s)
 sp.run(['python3','-I','-B',str(runner),'--root',str(stage)],check=True,timeout=90)
print('TV598_OUTPUT_SETTINGS_CURRENT_SOURCE_NOT_ANDROID')
