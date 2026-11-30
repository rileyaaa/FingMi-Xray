#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile the exact added methods and hook statements in a JVM-only boundary fixture."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROWS = 'b5fbebe2ad2989470e7477b8dae737a2705c2cac'

def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()

def exact_parts(path):
    raw = path.read_bytes()
    if blob(raw) != ROWS:
        raise RuntimeError('projection manifest drift')
    player, hosts = json.loads(raw)['rows']
    field_old, field_new = player['edits'][0]
    method_old, method_new = player['edits'][1]
    if not field_new.startswith(field_old+'\n') or not method_new.endswith(method_old):
        raise RuntimeError('not an additive method projection')
    return (field_new[len(field_old)+1:], method_new[:-len(method_old)],
            *[new for _, new in hosts['edits']])

SCAFFOLD = '''import java.util.*;

@interface Nullable {}
class MpvOptions {
  interface StringOptionWriter { void set(String name, String value); }
  void applyPreInit(StringOptionWriter writer) { writer.set("msg-level", "configured-preinit"); }
  void applyAppOwned(StringOptionWriter writer) { writer.set("msg-level", "configured-app"); }
}
class PlayerInfo {
  boolean released;
  boolean isReleased() { return released; }
}
class NativeLifecycle {
  boolean initialized;
  boolean isInitialized() { return initialized; }
}
class Properties {
  final List<String> writes;
  Properties(List<String> writes) { this.writes = writes; }
  void setStringOptionOrProperty(String name, String value) { writes.add(name+"="+value); }
}
class MpvPlayer {
  final List<String> writes = new ArrayList<>();
  final PlayerInfo playerInfo = new PlayerInfo();
  final NativeLifecycle nativeLifecycle = new NativeLifecycle();
  final Properties playbackProperties = new Properties(writes);
  final Thread applicationThread = Thread.currentThread();
  void verifyApplicationThread() {
    if (Thread.currentThread() != applicationThread) throw new IllegalStateException("looper");
  }
  void applySubtitleOffsetsToNative() { writes.add("existing-offset-hook"); }
FIELD
METHODS
}
class MpvPlayerHosts {
  final MpvPlayer player;
  final MpvOptions options = new MpvOptions();
  final Properties properties;
  MpvPlayerHosts(MpvPlayer player) { this.player=player; properties=player.playbackProperties; }
  void acceptedFileLoaded() {
LOADED
  }
  void applyPreInitOptions() {
PREINIT
  }
  void onInitialized() {
INITIALIZED
  }
}
public class LogModeContract {
  static int checks;
  static void expect(String label, Object actual, Object expected) {
    if (!Objects.equals(actual,expected)) throw new AssertionError(label+": "+actual+" != "+expected);
    checks++;
  }
  static void writes(MpvPlayer p, String label, String... values) {
    expect(label, p.writes, Arrays.asList(values)); p.writes.clear();
  }
  public static void main(String[] args) throws Exception {
    MpvPlayer p = new MpvPlayer();
    MpvPlayerHosts host = new MpvPlayerHosts(p);
    p.applyRuntimeLogMode(); writes(p,"unset inactive");
    host.applyPreInitOptions(); writes(p,"unset preserves preinit config","msg-level=configured-preinit");
    p.nativeLifecycle.initialized=true;
    host.onInitialized(); writes(p,"unset preserves app config","msg-level=configured-app");
    host.acceptedFileLoaded(); writes(p,"unset preserves offsets","existing-offset-hook");
    p.nativeLifecycle.initialized=false;
    p.setVerboseLoggingEnabled(true); writes(p,"inactive start deferred");
    host.applyPreInitOptions(); writes(p,"active preinit after config","msg-level=configured-preinit","msg-level=all=v");
    p.setVerboseLoggingEnabled(false); writes(p,"inactive stop deferred");
    host.applyPreInitOptions(); writes(p,"latest preinit after config","msg-level=configured-preinit","msg-level=all=info");
    p.nativeLifecycle.initialized=true;
    host.onInitialized(); writes(p,"latest postinit after config","msg-level=configured-app","msg-level=all=info");
    p.setVerboseLoggingEnabled(true); writes(p,"start initialized","msg-level=all=v");
    p.setVerboseLoggingEnabled(false); writes(p,"stop initialized","msg-level=all=info");
    p.setVerboseLoggingEnabled(false); writes(p,"repeat request reasserted","msg-level=all=info");
    host.acceptedFileLoaded(); writes(p,"late loaded uses latest","existing-offset-hook","msg-level=all=info");
    p.setVerboseLoggingEnabled(true); writes(p,"restart initialized","msg-level=all=v");
    host.acceptedFileLoaded(); writes(p,"next file uses current","existing-offset-hook","msg-level=all=v");
    p.nativeLifecycle.initialized=false;
    p.applyRuntimeLogMode(); writes(p,"inactive runtime ignored");
    host.applyPreInitOptions(); writes(p,"new session preserves player request","msg-level=configured-preinit","msg-level=all=v");
    p.nativeLifecycle.initialized=true;
    host.onInitialized(); writes(p,"new session reapplies request","msg-level=configured-app","msg-level=all=v");
    java.util.concurrent.atomic.AtomicReference<Throwable> wrong = new java.util.concurrent.atomic.AtomicReference<>();
    Thread thread=new Thread(()->{try { p.setVerboseLoggingEnabled(false); } catch(Throwable e) { wrong.set(e); }});
    thread.start(); thread.join(); expect("wrong thread",wrong.get() instanceof IllegalStateException,true);
    writes(p,"wrong thread no write");
    p.applyRuntimeLogMode(); writes(p,"wrong thread did not change mode","msg-level=all=v");
    MpvPlayer other=new MpvPlayer(); other.nativeLifecycle.initialized=true;
    other.applyRuntimeLogMode(); writes(other,"no cross-player state");
    p.playerInfo.released=true;
    p.setVerboseLoggingEnabled(false); writes(p,"released setter ignored");
    p.applyRuntimeLogMode(); writes(p,"released runtime ignored");
    p.applyRequestedLogMode(p.playbackProperties::setStringOptionOrProperty); writes(p,"released preinit request ignored");
    host.acceptedFileLoaded(); writes(p,"released callback no new log write","existing-offset-hook");
    System.out.println("PASS_MPV_LOG_MODE_PROJECTED_METHODS "+checks);
  }
}
'''

def source(parts):
    field, methods, loaded, preinit, initialized = parts
    output = SCAFFOLD
    for marker, value in zip(('FIELD','METHODS','LOADED','PREINIT','INITIALIZED'), parts):
        if output.count('\n'+marker+'\n') != 1:
            raise RuntimeError('fixture marker '+marker)
        output = output.replace('\n'+marker+'\n','\n'+value+'\n',1)
    return output

def execute(root, name, code, expected=None):
    folder = root/name
    folder.mkdir()
    java = folder/'LogModeContract.java'
    java.write_text(code,encoding='utf-8')
    subprocess.run(['javac','--release','8','-Xlint:-options','-d',str(folder),str(java)],check=True,timeout=30)
    result = subprocess.run(['java','-cp',str(folder),'LogModeContract'],capture_output=True,text=True,timeout=15)
    if expected is None:
        if result.returncode or result.stdout.strip() != 'PASS_MPV_LOG_MODE_PROJECTED_METHODS 26':
            raise RuntimeError(result.stdout+result.stderr)
        print(result.stdout.strip(),flush=True)
    else:
        if result.returncode == 0 or 'java.lang.AssertionError: '+expected+':' not in result.stderr:
            raise RuntimeError('mutant did not fail for expected reason '+name+'\n'+result.stdout+result.stderr)
        print('PASS_MPV_LOG_MODE_NEGATIVE',name,expected,flush=True)

def main():
    parts = exact_parts(Path(sys.argv[1]))
    baseline = source(parts)
    # Each mutant changes only one production statement in the generated fixture.
    mutants = (
        ('reverse-off','"all=v" : "all=info"','"all=v" : "all=v"','latest preinit after config'),
        ('early-write','!playerInfo.isReleased() && nativeLifecycle.isInitialized()','!playerInfo.isReleased()','inactive start deferred'),
        ('global-mode','private Boolean verboseLoggingEnabled;','private static Boolean verboseLoggingEnabled;','no cross-player state'),
        ('skip-preinit','        player.applyRequestedLogMode(properties::setStringOptionOrProperty);','        // missing preinit','active preinit after config'),
        ('skip-postinit','        options.applyAppOwned(properties::setStringOptionOrProperty);\n        player.applyRuntimeLogMode();','        options.applyAppOwned(properties::setStringOptionOrProperty);','latest postinit after config'),
        ('skip-loaded','        // player request, not a captured per-file logging option from an old load.\n        player.applyRuntimeLogMode();','        // player request, not a captured per-file logging option from an old load.','late loaded uses latest'),
        ('released-write','!playerInfo.isReleased() && verboseLoggingEnabled != null','verboseLoggingEnabled != null','released preinit request ignored'),
        ('wrong-thread','    verifyApplicationThread();\n    if (playerInfo.isReleased()) return;','    if (playerInfo.isReleased()) return;','wrong thread'),
    )
    with tempfile.TemporaryDirectory(prefix='fingmi-mpv-log-mode-') as tmp:
        root=Path(tmp)
        execute(root,'baseline',baseline)
        for name,old,new,expected in mutants:
            if baseline.count(old)!=1:
                raise RuntimeError('mutant anchor '+name)
            execute(root,name,baseline.replace(old,new,1),expected)
    print('PASS_MPV_LOG_MODE_MUTANTS',len(mutants),flush=True)

if __name__ == '__main__':
    main()
