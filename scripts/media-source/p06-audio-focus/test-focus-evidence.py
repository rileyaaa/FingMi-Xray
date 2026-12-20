from dataclasses import replace
from pathlib import Path
import runpy,unittest

f=runpy.run_path(str(Path(__file__).with_name('focus_evidence.py')))
APP=f['PKG']; HELPER=f['PULSE']; TITLE=f['LABEL']; A=10051; H=10073
CLOCKS=(10.,11.2,14.,15.,21.3,22.5)


def line(pkg,uid,gain,loss='none',client='AudioManager@abcFocus@001',token='android.os.BinderProxy@1234'):
    return (f'  source:{token} -- pack: {pkg} -- client: {client} -- gain: {gain} -- flags: {"DELAY_OK" if pkg==APP else ""} -- loss: {loss}'
            f' -- notified: true -- uid: {uid} -- attr: AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC'
            ' flags=0x0 tags= bundle=null -- sdk:36')


def dump(*rows,after='',policy='No external focus policy',call='false'):
    return '\n'.join(('Audio service synthetic fixture',f['HEADER'],*rows,'','',policy,'',
                     ' Notify on duck:  true','',f' In ring or call: {call}','','Audio routes:',after))


def raw(state,position,updated,pid=62,uid=A,tag='SyntheticOwner',title=TITLE, episode=f['EPISODE']):
    return (f'    {tag} {APP}/{tag} (userId=0)\n      ownerPid={pid}, ownerUid={uid}, userId=0\n'
            f'      package={APP}\n      active=true\n      metadata: size=2, description={title}, {episode}, null\n'
            f'      state=PlaybackState {{state={state}, position={position}, speed={0 if state.startswith("PAUSED") else 1}, updated={updated}, actions=1}}\n')


def trial():
    focus=dump(line(APP,A,'GAIN'))
    interrupted=dump(line(APP,A,'GAIN','LOSS_TRANSIENT'),line(HELPER,H,'GAIN_TRANSIENT',client='AudioManager@efgFocus@002'))
    def sample(i,state,position,updated,fac=focus):
        answer=f['read'](CLOCKS[i],'abc123',62,fac,raw(state,position,updated),A,H)
        assert answer is not None
        return answer
    p='PLAYING(3)'; stop='PAUSED(2)'
    return dict(arm=12.,rel=20.5,attempt_end=24.,app_uid=A,probe_uid=H,
        before=(sample(0,p,4200,10000),sample(1,p,5270,11100)),
        transient=(sample(2,stop,5600,12300,interrupted),sample(3,stop,5608,12300,interrupted)),
        after=(sample(4,p,6000,20600),sample(5,p,7080,21600)),
        finished_audio=dump(),proper_exit=True,helper_ended=True)

class Transcript(unittest.TestCase):
    def test_pause_while_real_focus_owner_is_second_then_continue_original_title(self):
        self.assertEqual(f['before_after'](**trial()),'P06_TRANSIENT_PAUSE_SAME_TITLE_RESUME_RELEASE')

    def test_only_live_stack_and_exact_signed_packages(self):
        cases=(dump(line(APP,A,'GAIN'),after=line(HELPER,H,'GAIN_TRANSIENT')),
               dump(after=line(HELPER,H,'GAIN_TRANSIENT')))
        self.assertEqual(tuple(len(f['current'](x,A,H)) for x in cases),(1,0))
        negatives=(dump(line(APP,A,'GAIN'),after=f['HEADER']),
                   dump(line(APP,H,'GAIN')),dump(line('org.alien.music',A,'GAIN')),
                   dump(line(APP,A,'GAIN'),policy='External focus policy: x, focus owners:'),
                   dump(line(APP,A,'GAIN'),call='true'),dump(line(APP,A,'GAIN'),line(APP,A,'GAIN')),
                   dump(line(APP,A,'GAIN')).split('Audio routes:')[0].split('No external focus policy')[0],
                   dump(line(APP,A,'GAIN').replace('-- flags: DELAY_OK ', '-- flags:  ')),
                   dump(line(APP,A,'GAIN').replace('DELAY_OK','DELAY_OK|LOCK')),
                   dump(line(APP,A,'GAIN').replace('DELAY_OK','DELAY_OK|PAUSES_ON_DUCKABLE_LOSS')),
                   dump(line(APP,A,'GAIN'),line(HELPER,H,'GAIN_TRANSIENT').replace('-- flags:  ','-- flags: DELAY_OK ')))
        for invalid in negatives:self.assertIsNone(f['current'](invalid,A,H))

    def test_changed_player_same_title_forged_focus_or_seek_never_passes(self):
        for field,index,overrides,expected in (
          ('after',0,{'window':'b3'},'PLAYER_OWNER_CHANGED'),
          ('after',0,{'media':replace(trial()['after'][0].media,record_tag='new-same-title')},'PLAYER_OWNER_CHANGED'),
          ('transient',0,{'stack':trial()['before'][0].stack},'TRANSIENT_GRANT_UNPROVEN'),
          ('transient',0,{'media':replace(trial()['transient'][0].media,status='BUFFERING')},'FOCUS_PAUSE_UNPROVEN'),
          ('transient',0,{'media':replace(trial()['transient'][0].media,updated=10000)},'FOCUS_PAUSE_UNPROVEN'),
          ('after',0,{'stack':None},'AUDIO_STACK_UNPROVEN'),
          ('after',0,{'at':19.},'TIMELINE_ORDER_UNPROVEN'),
          ('before',1,{'media':replace(trial()['before'][1].media,updated=10000)},'PLAYBACK_PROGRESS_UNPROVEN'),
          ('after',0,{'media':replace(trial()['after'][0].media,position=11500)},'PLAYBACK_PROGRESS_UNPROVEN')):
            with self.subTest(expected=expected):
                t=trial(); p=list(t[field]);p[index]=replace(p[index],**overrides);t[field]=tuple(p)
                self.assertEqual(f['before_after'](**t),'P06_'+expected)
        t=trial();t['after']=tuple(replace(s,media=replace(s.media,position=s.media.position+7200)) for s in t['after'])
        self.assertEqual(f['before_after'](**t),'P06_REGAIN_POSITION_UNPROVEN')

    def test_no_pass_without_helper_abandon_focus_and_normal_back_release(self):
        for update in ({'helper_ended':False},{'proper_exit':False},{'finished_audio':dump(line(APP,A,'GAIN'))},
                       {'finished_audio':dump(line(HELPER,H,'GAIN_TRANSIENT'))}):
            self.assertEqual(f['before_after'](**{**trial(),**update}),'P06_FOCUS_OR_SESSION_RELEASE_UNPROVEN')

    def test_current_title_pid_and_live_status_are_required_at_parse_boundary(self):
        focus=dump(line(APP,A,'GAIN'))
        for data in (raw('PLAYING(3)',100,1000,title='OTHER'),raw('PLAYING(3)',100,1000,episode='OTHER'),raw('PLAYING(3)',100,1000,pid=77),
                     raw('PLAYING(3)',100,1000,uid=12345),raw('PLAYING(3)',100,1000).replace('active=true','active=false')):
            self.assertIsNone(f['read'](10.,'abc',62,focus,data,A,H))

if __name__=='__main__': unittest.main(verbosity=2)
