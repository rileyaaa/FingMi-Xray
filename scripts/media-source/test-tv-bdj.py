"""Exercise actual CatVod BD-J ZIP and ELF checks without an APK, Android or JVM payload."""
import hashlib
import io
from pathlib import Path
import runpy
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
TV = runpy.run_path(str(HERE / 'tv-source.py'))
REPO = TV['REPO']
VM = (REPO / 'app/src/main/java/com/fongmi/android/tv/model/ModuleViewModel.java').read_text()
RUNTIME = (REPO / 'catvod/src/main/java/com/github/catvod/utils/RuntimeModule.java').read_text()
ARCHIVE = 'assets/bdj/runtime.zip'


def project():
    checked = TV['module_health'](VM)
    assert 'BdjRuntime' not in checked
    assert 'module.validate(new File(installed));' in checked
    assert 'revision.equals(module.requireRevision())' in checked
    assert 'RuntimeModule.MPV ? R.string.module_environment_ready' in checked
    assert 'boolean restart = module.isRestartRequired();' in checked
    for anchor in ['import androidx.media3.exoplayer.iso.BdjRuntime;',
                   'case BDJ -> BdjRuntime.prepare(getApplication(), signal);',
                   'module == RuntimeModule.BDJ || module == RuntimeModule.MPV ? R.string.module_environment_ready',
                   'module == RuntimeModule.BDJ ? BdjRuntime.getStatus(getApplication()).restartRequired : module.isRestartRequired()']:
        for stale in [VM.replace(anchor, ''), VM + '\n' + anchor + '\n']:
            try:
                TV['module_health'](stale)
            except ValueError:
                continue
            raise AssertionError('accepted stale or duplicate anchor')


def source():
    methods = RUNTIME[RUNTIME.index('    private static void verifyPayload('):RUNTIME.index('    private static int signatureFlags()')]
    record = RUNTIME[RUNTIME.index('    private record Payload('):].split('    }', 1)[0] + '    }\n'
    return '''import java.io.*;
import java.security.MessageDigest;
import java.util.HashSet;
import java.util.zip.*;
public class PayloadCheck {
''' + record + methods + '''
    public static void main(String[] args) throws Exception {
        for (int i = 0; i < args.length; i += 5) {
            try (ZipFile apk = new ZipFile(args[i])) {
                var metadata = new Payload("assets/bdj/runtime.zip", args[i+2], Long.parseLong(args[i+3]));
                try {
                    verifyPayload(apk, args[i+1], metadata);
                    if (!args[i+4].equals("ok")) throw new AssertionError("Unexpected acceptance: " + args[i]);
                } catch (IOException bad) {
                    if (args[i+4].equals("ok") || !String.valueOf(bad.getMessage()).contains(args[i+4])) throw bad;
                }
            }
        }
    }
}
'''


def check(directory):
    probe = directory / 'PayloadCheck.java'
    probe.write_text(source())
    inputs = []
    for abi, name, bits, machine in [('armeabi-v7a', 'arm', 1, 40), ('arm64-v8a', 'aarch64', 2, 183)]:
        jvm = 'j2re-image/lib/' + name + '/server/libjvm.so'
        rt = 'j2re-image/lib/rt.jar'
        header = b'\x7fELF' + bytes([bits, 1]) + bytes(12) + bytes([machine, 0])
        complete = {jvm: header, rt: b'synthetic'}
        for mode, entries, expected in [
                ('intact', complete, 'ok'),
                ('missing', {rt: b'synthetic'}, 'Incomplete'),
                ('empty', {**complete, rt: b''}, 'Incomplete'),
                ('wrong-target', {**complete, jvm: header[:18] + bytes([40 if machine == 183 else 183, 0])}, 'ELF ABI'),
                ('wrong-size', complete, 'payload size'),
                ('wrong-digest', complete, 'payload digest')]:
            memory = io.BytesIO()
            with zipfile.ZipFile(memory, 'w', zipfile.ZIP_DEFLATED) as inner:
                for p, data in entries.items():
                    inner.writestr(p, data)
            raw = memory.getvalue()
            outer = directory / (name + '-' + mode + '.zip')
            with zipfile.ZipFile(outer, 'w') as apk:
                apk.writestr(ARCHIVE, raw)
            digest = '0' * 64 if mode == 'wrong-digest' else hashlib.sha256(raw).hexdigest()
            inputs.extend([str(outer), abi, digest, str(len(raw) + int(mode == 'wrong-size')), expected])
    subprocess.run(['java', probe, *inputs], check=True)
    print("TV_BDJ module check, 8 source guards and", len(inputs) // 5, "payload cases; not an Android install/VM proof")


if __name__ == '__main__':
    project()
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
