#!/usr/bin/env python3
"""Current TV backup selection with the unchanged 593 synthetic host fixture.

Actual current manager, selection, dialog, adapter and gzip methods are used.
Android widgets/stat providers and database payloads are inert host doubles;
these checks do not establish Room, Android storage permission or device parity.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,re,subprocess

ROOT=Path(__file__).resolve().parents[2]
BASE='app/src/main/java/com/fongmi/android/tv/'
TV='app/src/leanback/java/com/fongmi/android/tv/'

def source(path):
    override=ROOT/'tv/overrides'/path
    return (override if override.is_file() else ROOT/path).read_text()

def nested(src,anchor,replacement):
    return src[src.index(anchor):].replace(anchor,replacement,1)

def method(src,signature):
    found=re.findall(r'(?m)^    '+re.escape(signature)+r'\s*\{[\s\S]*?^    \}',src)
    assert len(found)==1,signature
    return found[0]

manager=source(BASE+'db/BackupManager.java')
selection=nested(source(TV+'db/TvBackupSelection.java'),'public final class TvBackupSelection','static final class TvBackupSelection')
adapter=nested(source(TV+'ui/adapter/RestoreAdapter.java'),'public class RestoreAdapter','static class RestoreAdapter')
dialog=nested(source(TV+'ui/dialog/RestoreDialog.java'),'public class RestoreDialog','static class RestoreDialog')
setting=method(source(TV+'ui/activity/SettingActivity.java'),'public void restoreBackup(TvBackupSelection item)')
archive=source('catvod/src/main/java/com/github/catvod/utils/Archive.java')
gzip='\n'.join(method(archive,n) for n in ('private static File createTempFile(File target) throws IOException','public static boolean gzipCompress(byte[] data, File target)','private static void writeGzip(byte[] data, File target) throws IOException','public static String readGzip(File file)'))
fixture=(ROOT/'scripts/tv598/BackupFlow.java.in').read_text()
assert hashlib.sha256(fixture.encode()).hexdigest()=='0b1ee48dff32277ffb8e18e5e3a11d7d8a2e6d108f7338b11c3207da1f453d27'
for key,value in [('@@MANAGER@@',nested(manager,'public final class BackupManager','static final class BackupManager')),('@@SELECTION@@',selection),('@@ADAPTER@@',adapter),('@@DIALOG@@',dialog),('@@SETTING@@',setting),('@@GZIP@@',gzip),('@@NEW@@','true')]:
    assert fixture.count(key)==1,key
    fixture=fixture.replace(key,value)
assert not re.search(r'@@[A-Z]+@@',fixture)
with TemporaryDirectory(prefix='tv598-backup-row-') as td:
    p=Path(td)/'BackupFlow.java';p.write_text(fixture)
    subprocess.run(['javac','--release','17','-encoding','UTF-8','-d',td,str(p)],check=True,timeout=45)
    subprocess.run(['java','-cp',td,'BackupFlow',td],check=True,timeout=30)
print('TV598_BACKUP_SELECTION_HOST_ONLY')
