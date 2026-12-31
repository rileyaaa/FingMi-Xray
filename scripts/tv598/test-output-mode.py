#!/usr/bin/env python3
"""Actual pure output policy plus source wiring; no Android/frame claim."""
from pathlib import Path
import subprocess as sp,tempfile
root=Path(__file__).resolve().parents[2]
base=root/'tv/overrides/app/src'
source=base/'main/java/androidx/media3/ui/TvOutputMode.java'
harness='''import androidx.media3.ui.TvOutputMode;
public class OutputModeContract {
  public static void main(String[] args) {
    int n=0;
    for(boolean preference:new boolean[]{false,true}) {
      boolean unchanged=preference;
      for(int i=0;i<4;i++) {
        if(!TvOutputMode.useTexture(preference,true)) throw new AssertionError("MPV must report real frames");
        if(TvOutputMode.useTexture(preference,false)!=unchanged) throw new AssertionError("EXO preference changed");
        n+=2;
      }
    }
    System.out.println("TV598_OUTPUT_MODE "+n+" PASS PURE_POLICY_NOT_ANDROID");
  }
}'''
with tempfile.TemporaryDirectory(prefix='tv598-output-') as folder:
 d=Path(folder);(d/'OutputModeContract.java').write_text(harness)
 sp.run(['javac','--release','17','-d',str(d),str(source),str(d/'OutputModeContract.java')],check=True)
 sp.run(['java','-cp',str(d),'OutputModeContract'],check=True)
body=(base/'main/java/androidx/media3/ui/TvPlayerOutput.java').read_text()
assert 'texture = TvOutputMode.useTexture(texture, mpvOwner);' in body
ui=(base/'leanback/java/com/fongmi/android/tv/ui/activity/SettingOutputActivity.java').read_text()
method=ui[ui.index('    private void setRender('):ui.index('    private void setTunnel(')]
assert method.index('if (PlayerSetting.isMpv())')<method.index('return; // Preserve')<method.index('OutputSetting.putRender')
assert 'PlayerSetting.isMpv() ? "Texture" : renderModes[OutputSetting.getRender()]' in ui
print('TV598_OUTPUT_MODE_WIRING SOURCE_ONLY_PASS')
