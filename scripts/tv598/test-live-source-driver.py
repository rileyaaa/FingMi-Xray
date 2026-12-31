#!/usr/bin/env python3
from pathlib import Path
import runpy
p=Path(__file__).with_name('android-live-source-ui.py');d=runpy.run_path(str(p));f=d['rejected_sources']()
assert set(f)=={'/empty-body.txt','/truncated-list.m3u','/malformed.json','/bad-http.txt'} and f['/empty-body.txt']==b'' and f['/truncated-list.m3u']==b'#EXTM3U\n#EXTINF:-1,Unfinished\n'
for raw,expect in [('  mCurrentFocus=Window{1a2b u0 com.test/.SettingActivity}', '1a2b'),('  mCurrentFocus=Window{1a2b u0 other/.SettingActivity}',None),('',None)]:assert d['window']({'shell':lambda *args:raw},'com.test')==expect
s=p.read_text();assert "window(old,package)==base" in s and "LIVE_SOURCE_INVALID_REPLACED_ACTIVE_URL" in s and 'changed>500' in s and "state[:2]==('1',3)" in s
assert 'sqlite' not in s and 'setAccessible' not in s
runner=Path(__file__).with_name('android-vod-playback.py').read_text();assert 'self.send_response(503)' in runner and 'self.server.rejected_bodies.add(self.path)' in runner
assert "LIVE_REPLACEMENT_COMPLETED_HTTP" in s and "LIVE_REPLACEMENT_SELECTION_WRONG" in s
assert "LIVE_REPLACEMENT_OLD_MEDIA_REQUEST" in s and "NEW_SOURCE_SURVIVES_NEXT_REJECTION" in s
assert "server.rejected_bodies.discard(path)" in s and "server.guide_bodies.discard(path)" in s
print('TV598_LIVE_SOURCE_DRIVER 10 fixture/window/positive replacement guards, not Android acceptance')
