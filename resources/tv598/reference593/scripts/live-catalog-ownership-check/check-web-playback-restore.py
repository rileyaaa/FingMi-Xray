# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the Activity lifecycle and the WebView scripts against local HTML video doubles.

Project the production lifecycle and control methods, keeping Android dispatch
and JavaScript scheduling deterministic. No devices or remote pages are used.
"""
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
UI = HERE.parents[1] / 'app/src/main/java/com/fongmi/android/tv/ui'


def methods(path, required, optional=()):
    text = path.read_text(encoding='utf-8')
    declarations = []
    for name in (*required, *optional):
        found = re.findall(r'(?ms)^    (?:public |protected |private )?\w+ '
                           + name + r'\([^\n]*\) \{.*?^    \}', text)
        if not found and name in required:
            raise ValueError(f'{path.name}: missing {name}')
        declarations += found
    return '\n'.join(declarations)


scripts = (UI / 'custom/BrowserScripts.java').read_text(encoding='utf-8').partition('\n\n')[2]
activity = methods(UI / 'activity/PlaybackActivity.java', ('pauseWebPlaybackForResume', 'restoreWebPlayback',
                                                        'pauseWebPlayback', 'resumeWebPlayback'))
web = methods(UI / 'custom/BrowserWebView.java', ('pauseVideo', 'resumeVideo', 'isPlaybackPaused'),
              ('pauseVideoForResume', 'resumeVideoAfterPause'))
projection = '''
import java.util.Base64;
import java.nio.charset.StandardCharsets;
class LifecycleProjection {
    static class Web {
        boolean released, failureReported, playbackPaused, playbackActive = true;
        int relativeSeekGeneration;
        void evaluateJavascript(String js, Object cb) {
            System.out.println("js " + Base64.getEncoder().encodeToString(js.getBytes(StandardCharsets.UTF_8)));
        }
        void cancelPlaybackTasks() {}
        void reportPlaying(boolean value) { if (value) throw new AssertionError(); }
        void requestTargetScan() { System.out.println("scan"); }
''' + web + '''
    }
    final Web webView = new Web();
    Object pendingResume;
    boolean resumeWebPlaybackOnResume, playbackReplaced, finishing;
    boolean owner = true;
    boolean isBindingOwner() { return owner; }
    boolean isFinishing() { return finishing; }
    boolean isWebPlaybackActive() { return webView.playbackActive; }
    void stopNativePlaybackForWeb() { System.out.println("stopNative"); }
''' + activity + '''
    public static void main(String[] args) {
        System.out.println("activate " + Base64.getEncoder().encodeToString(BrowserScripts.ACTIVATE.getBytes(StandardCharsets.UTF_8)));
        LifecycleProjection a = new LifecycleProjection();
        for (String op : args) {
            switch (op) {
                case "|" -> a = new LifecycleProjection();
                case "background" -> a.pauseWebPlaybackForResume();
                case "return" -> a.restoreWebPlayback();
                case "manual-pause" -> a.pauseWebPlayback();
                case "manual-play" -> a.resumeWebPlayback();
                case "finish" -> a.finishing = true;
                case "lose-binding" -> a.owner = false;
                case "claim-binding" -> a.owner = true;
                case "native-replaced" -> a.playbackReplaced = true;
            }
            System.out.println("end " + op);
        }
    }
}
''' + scripts

with tempfile.TemporaryDirectory() as temporary:
    java = Path(temporary) / 'LifecycleProjection.java'
    java.write_text(projection, encoding='utf-8')
    raise SystemExit(subprocess.run(['node', str(HERE / 'check-web-playback-restore.js'), str(java)],
                                    timeout=35).returncode)
