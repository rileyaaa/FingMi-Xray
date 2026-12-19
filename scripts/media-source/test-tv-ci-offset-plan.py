"""Verify the exact isolated scope, clocks and finite failure handling; fake Android only."""
from ast import FunctionDef,Module,parse
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import hashlib,os,re,runpy,stat,subprocess,time,unittest,zipfile
D=Path(__file__).resolve().parent
R=D/'tv-emulator-test.py'; C=runpy.run_path(str(D/'tv-ci-receipt.py')); L=runpy.run_path(str(D/'tv-ci-lane.py'))
P=runpy.run_path(str(D/'p08-offset/offset-case.py'))
CASE='P08_OFFSET'; ABI='arm64-v8a'; SHA='b'*64; WHO={'run':'905','attempt':'1','job':'android-test','source':'e'*40}

class Stop(Exception):pass

def req(condition,message):
    if not condition:raise Stop(message)

class Proof(unittest.TestCase):
    def run_fake(self,variant='good',*,budget=1120):
        invoked=[]
        with TemporaryDirectory() as temp:
            root=Path(temp); apk=root/'synthetic.apk'; apk.write_bytes(b'fake attested candidate')
            rec=C['Receipt'](root/'receipt',WHO); rec.start(regression=True,subtitle_offset=True)
            for state in C['PHASES'][1:]:rec.advance(state)
            def offset(tv,vod,proof,codec,control,scope,media,report,*,deadline):
                self.assertTrue(P['allowable'](scope))
                self.assertEqual(media.name,'synthetic-sidecar-intro.mp4')
                self.assertTrue(callable(control)); self.assertTrue(620<=deadline-time.monotonic()<=1120)
                b=tv['REPORT'].load();self.assertEqual(b['identity'],WHO)
                self.assertEqual(b['tests'][ABI].get('cases',{}),{CASE:'STARTED'})
                self.assertEqual(b['tests'][ABI]['apk_sha256'],SHA)
                invoked.append('offset')
                if variant=='unsupported':raise P['NotWitnessed']('OFFSET_ENVIRONMENT_NOT_RUN')
                for part in P['STAGES'][:2 if variant in ('partial','leak') else None]:report(part)
                if variant=='partial':raise P['NotWitnessed']('OFFSET_EDGE_UNWITNESSED')
                if variant=='leak':raise P['NotWitnessed']('foreign secret-like raw output')
                return True
            def load(path):
                f=Path(path).name
                if f=='offset-case.py':return {'run':offset,'Scope':P['Scope']}
                if f in ('tv-ci-vod.py','tv-ci-vod-codec.py'):return {}
                raise AssertionError('unexpected scoped fixture: '+f)
            @contextmanager
            def helper(*_):
                invoked.append('controls')
                try:yield lambda *_: True
                finally:invoked.append('helper-removed')
            def shell(*a,**_):
                if a==('dumpsys','activity','lastanr'):return ''
                if a==('pm','clear','com.fongmi.android.tv'):
                    invoked.append('fresh');return 'Success'
                raise AssertionError(a)
            def adb(*a,**_):
                if a==('uninstall','com.fongmi.android.tv'):
                    invoked.append('uninstalled');return 'Success'
                if a[:1]==('logcat',):return ''
                raise AssertionError(a)
            def apk_proof(abi,path,sha):self.assertEqual((abi,path,sha),(ABI,apk,SHA))
            def forbidden(*a,**k):raise AssertionError('unrelated old case or native diagnosis')
            env=dict(CI=C,REPORT=rec,PKG='com.fongmi.android.tv',MEDIA={'MEDIA':{},'helper':helper},
                     require=req,Stop=Stop,shell=shell,adb=adb,package_info=apk_proof,start=lambda:None,
                     Path=Path,runpy=N(run_path=load),__file__=str(R),re=re,time=time,sp=subprocess,
                     ET=N(ParseError=LookupError),failure_codes=lambda *_:(),manifest=forbidden,
                     resume_suite=forbidden,draft_suite=forbidden,media_suite=forbidden,clean_activity=forbidden)
            [node]=[x for x in parse(R.read_text()).body if isinstance(x,FunctionDef) and x.name=='batch']
            exec(compile(Module([node],[]),'OFFSET_SCOPED_BATCH','exec'),env)
            output=StringIO()
            with redirect_stdout(output):res=env['batch'](ABI,apk,root,SHA,regression=({},time.monotonic()+budget))
            rec.finish(); b=rec.load(); self.assertLessEqual(len(C['encode'](b)),8192)
            return b,res,invoked,output.getvalue()

    def test_one_actual_batch_wrapper_only_offsets_no_old_subtitle_or_a02(self):
        body,failed,seen,_=self.run_fake()
        self.assertEqual(body['final'],'VERIFIED_TV_ARM64_SUBTITLE_OFFSET')
        self.assertEqual(body['tests'][ABI]['proof'],{CASE:list(P['STAGES'])})
        self.assertEqual(body['tests'][ABI]['cases'],{CASE:'VERIFIED'})
        self.assertEqual(failed,[])
        self.assertEqual(seen,['fresh','controls','offset','helper-removed','uninstalled'])

    def test_partial_or_untrusted_reason_not_passed_or_echoed(self):
        for v,err in [('partial','OFFSET_EDGE_UNWITNESSED'),('leak','OFFSET_EVIDENCE_CONTRACT_REFUSED')]:
            b,fail,seen,log=self.run_fake(v)
            self.assertEqual(fail,[CASE]);self.assertEqual(b['tests'][ABI]['cases'],{CASE:'ASSERTION_NOT_MET'})
            self.assertEqual(b['tests'][ABI]['proof'],{CASE:list(P['STAGES'][:2])})
            self.assertIn(err,log);self.assertNotIn('foreign secret-like',log);self.assertEqual(seen[-1],'uninstalled')

    def test_no_story_when_timing_or_android_scope_missing(self):
        for v,budget in [('good',651),('unsupported',1120)]:
            body,failed,seen,_=self.run_fake(v,budget=budget)
            self.assertEqual(failed,[CASE]);self.assertEqual(body['tests'][ABI]['cases'],{CASE:'NOT_RUN'})
            self.assertEqual(body['tests'][ABI]['proof'],{});self.assertEqual(seen[-1],'uninstalled')
            if v=='good':self.assertNotIn('controls',seen)

    def test_helper_compact_archive_unchanged_or_rejected(self):
        helper=runpy.run_path(str(D/'tv-ci-media-helper.py'))
        self.assertEqual(helper['MAX_HELPER'],128*1024)
        # Identical synthetic generated DEX bytes at the packaging boundary.
        # This exercises real ZIP readers, not Android, D8 or the signer.
        body=b'dex\n035\x00'+(b'public synthetic menu fixture constant\x00'*4100)
        with TemporaryDirectory() as tmp:
            root=Path(tmp); dex=root/'classes.dex'; dex.write_bytes(body)
            old=root/'stored.apk'; anew=root/'compact.apk'
            for apk in (old,anew):
                with zipfile.ZipFile(apk,'x') as z:z.writestr('AndroidManifest.xml',b'fixture manifest')
            with zipfile.ZipFile(old,'a') as z:z.write(dex,'classes.dex',compress_type=zipfile.ZIP_STORED)
            helper['pack_dex'](anew,dex)
            self.assertGreater(old.stat().st_size,helper['MAX_HELPER'])
            self.assertLess(anew.stat().st_size+4096,helper['MAX_HELPER'])
            with zipfile.ZipFile(old) as left, zipfile.ZipFile(anew) as right:
                self.assertEqual({k:left.read(k) for k in left.namelist()},
                                 {k:right.read(k) for k in right.namelist()})
                self.assertEqual(right.getinfo('classes.dex').compress_type,zipfile.ZIP_DEFLATED)
                self.assertEqual(right.testzip(),None)
                self.assertEqual(right.read('classes.dex'),body)
            frozen=anew.read_bytes()
            with self.assertRaisesRegex(ValueError,'^MEDIA_HELPER_DUPLICATE_DEX$'):
                helper['pack_dex'](anew,dex)
            self.assertEqual(anew.read_bytes(),frozen)
        manifest=('org.fingmi593.wholeproof\n'
                  'A: android:testOnly(0x01010272)=true\n'
                  'A: android:allowBackup(0x01010280)=false\nE: instrumentation .WholeProof')
        helper['verify'](manifest,['AndroidManifest.xml','classes.dex'])
        with self.assertRaisesRegex(ValueError,'^MEDIA_HELPER_MANIFEST$'):
            helper['verify'](manifest+'\nA: android:useEmbeddedDex(0x01010592)=true',
                             ['AndroidManifest.xml','classes.dex'])

    def test_only_exact_local_fribidi_archive_can_replace_official_fetch(self):
        producer=D/'build-mpv.py'
        names={'locked_checkout','inputs'}
        projection=[n for n in parse(producer.read_text()).body
                    if isinstance(n,FunctionDef) and n.name in names]
        self.assertEqual(len(projection),2)
        pin=lambda b:hashlib.sha256(b).hexdigest()
        class End(Exception):pass
        def checked(data,checksum,name):
            if pin(data)!=checksum:raise ValueError(name)
            return data
        body=b'tiny ordinary synthetic source marker'
        name='fribidi-1.0.18.tar.xz'
        url='https://github.com/fribidi/fribidi/releases/download/v1.0.18/fribidi-1.0.18.tar.xz'
        row=(pin(body),name,url)
        with TemporaryDirectory() as tmp:
            root=Path(tmp); stash=root/'locked-upstream'; stash.mkdir(); source=stash/name
            (root/'mpv.lock').write_text(' '.join(row)+'\n'); (root/'disc.lock').write_text('')
            calls=[]
            def run(args):
                calls.append(args)
                if args[0]=='curl':return body
                if args[0]=='dpkg-deb':raise End()
                self.fail('unexpected command')
            g=dict(HERE=root,FONT='font',LOCK=root/'mpv.lock',os=os,stat=stat,re=re,
                   FRIBIDI_CHECKOUT=row,FRIBIDI_BYTES=len(body),require=req,checked=checked,
                   subprocess=N(check_output=run))
            exec(compile(Module(projection,[]),'EXACT_MPV_LOCAL_INPUT','exec'),g)
            take=g['locked_checkout']
            self.assertIsNone(take(*row))
            self.assertIsNone(take(row[0],name,'https://other.invalid/not-allowed'))
            source.write_bytes(body)
            self.assertEqual(take(*row),body)
            def collect(label,offline=None):
                dest=root/label;dest.mkdir()
                with redirect_stdout(StringIO()):
                    with self.assertRaises(End):g['inputs'](dest,offline)
                self.assertEqual((dest/'inputs'/name).read_bytes(),body)
            collect('checkout')
            self.assertEqual([a[0] for a in calls],['dpkg-deb'])
            source.write_bytes(b'x'*len(body))
            with self.assertRaises(ValueError):take(*row)
            (root/'bad').mkdir()
            with self.assertRaises(ValueError):g['inputs'](root/'bad',None)
            self.assertEqual([a[0] for a in calls],['dpkg-deb'])
            offline=root/'offline';offline.mkdir();(offline/name).write_bytes(body)
            collect('offline-priority',offline) # A malformed checkout cannot override explicit offline inputs.
            source.unlink()
            source.symlink_to(offline/name)
            with self.assertRaisesRegex(ValueError,'FRIBIDI_CHECKOUT_FILE'):take(*row)
            source.unlink()
            os.mkfifo(source)
            with self.assertRaisesRegex(Stop,'FRIBIDI_CHECKOUT_SIZE'):take(*row)
            source.unlink()
            stash.rmdir()
            stash.symlink_to(offline,target_is_directory=True)
            with self.assertRaisesRegex(ValueError,'FRIBIDI_CHECKOUT_DIRECTORY'):take(*row)
            stash.unlink()
            collect('no-checkout')
            self.assertEqual([a[0] for a in calls],['dpkg-deb','dpkg-deb','curl','dpkg-deb'])
            self.assertEqual(calls[-2][-1],url)
            self.assertIn('=https',calls[-2]);self.assertIn('--max-filesize',calls[-2])

    def test_existing_single_trigger_and_exact_new_gate(self):
        raw=b'mode=full\nscope=tv-subtitle-offset\nrun=20261218t181201z-01\n'
        self.assertTrue(L['tv_regression_marker'](raw));self.assertFalse(L['xray_probe_marker'](raw))
        self.assertFalse(L['tv_regression_marker'](raw+b'\n'))
        self.assertEqual(C['case_order'](36),(CASE,));self.assertNotIn(CASE,C['case_order'](35))
        flow=(D.parent.parent/'.github/workflows/fingmi593-tv-test.yml').read_text()
        self.assertIn("paths: ['.ac/fingmi593-tv-test']",flow);self.assertNotIn('workflow_dispatch:',flow)
        regular=flow.split("if grep -Fxq 'scope=tv-subtitle-offset' .ac/fingmi593-tv-test; then",1)[1].split('exit 0',1)[0]
        self.assertNotRegex(regular,r'xray|diagnostic|deploy|release|upload|sign')
        self.assertIn('test-tv-ci-offset-plan.py',regular)
        start='      - name: Type-check all TV App sources against the same open pair (no Gradle, no signing)\n'
        self.assertEqual(flow.count(start),1)
        stage=flow.split(start,1)[1].split('\n      - name:',1)[0]
        self.assertIn("if: ${{ steps.lane.outputs.mode == 'full' && success() }}",stage)
        block=stage.split('        run: |\n',1)[1].splitlines()
        self.assertTrue(block and all(line.startswith('          ') for line in block))
        block=[line[10:] for line in block]
        package='  bash scripts/xray-android-repro/check-tv.sh --stage-package'
        self.assertEqual(block.count(package),1)
        branch=block.index(package)
        starts=[i for i,line in enumerate(block[:branch]) if line.startswith('if grep ')]
        self.assertTrue(starts)
        gates=block[starts[-1]:branch]
        self.assertTrue(1<=len(gates)<=12)
        other='  FINGMI_STAGE_BRIDGE=1 bash scripts/xray-android-repro/check-tv.sh --runner'
        self.assertEqual(block[branch:branch+4],[package,'else',other,'fi'])
        for i,line in enumerate(gates):
            # A bounded subset of the actual shell predicates, then harmless
            # logging stubs: no script, build, or alternate diagnostic runs.
            prefix='if ' if i==0 else '   '
            suffix='; then' if i+1==len(gates) else ' ||'
            self.assertTrue(line.startswith(prefix) and line.endswith(suffix))
            predicate=line[len(prefix):-len(suffix)]
            self.assertRegex(predicate,r"^grep -(?:E|F)(?:qx|xq) 'scope=tv-[a-z0-9|()?-]+' \.ac/fingmi593-tv-test$")
        command='\n'.join(['set -euo pipefail',*gates,*block[branch:branch+4]])+'\n'
        with TemporaryDirectory(prefix='p08-scope-') as tmp:
            root=Path(tmp); p=root/'bin';p.mkdir()
            (root/'.ac').mkdir()
            (p/'grep').symlink_to('/usr/bin/grep')
            gate=p/'bash'
            gate.write_text("""#!/bin/sh
case "$*" in
  'scripts/xray-android-repro/check-tv.sh --stage-package') printf '%s\n' 'PACKAGE_ONLY';;
  *) printf '%s\n' 'REJECTED_ALT_DISPATCH'; exit 73;;
esac
""")
            gate.chmod(0o700)
            mark=root/'.ac/fingmi593-tv-test'
            def route(body,marker):
                mark.write_bytes(marker)
                r=subprocess.run(['/bin/bash','-c',body],cwd=root,env={'PATH':str(p)},text=True,
                                 capture_output=True,timeout=5,check=False)
                return r.returncode,r.stdout.splitlines()
            for scope in (b'tv-subtitle-offset',b'tv-settings-prefs',b'tv-external-player',b'tv-category-filters'):
                mark_bytes=raw.replace(b'tv-subtitle-offset',scope)
                self.assertTrue(L['tv_regression_marker'](mark_bytes))
                self.assertEqual(route(command,mark_bytes),(0,['PACKAGE_ONLY']))
            unlisted=raw.replace(b'tv-subtitle-offset',b'tv-subtitle-offset-shadow')
            self.assertFalse(L['tv_regression_marker'](unlisted))
            self.assertEqual(route(command,unlisted),(73,['REJECTED_ALT_DISPATCH']))
            missing=command.replace('subtitle-offset|','').replace('|subtitle-offset','')
            self.assertNotIn('subtitle-offset',missing)
            self.assertEqual(route(missing,raw),(73,['REJECTED_ALT_DISPATCH']))

if __name__=='__main__':unittest.main(verbosity=2)
