"""Exact new two ordinary stock Android cases, replayed against private host doubles."""
from ast import FunctionDef,Module,parse
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import re,runpy,subprocess,time,unittest

D=Path(__file__).resolve().parent
RUN=D/'tv-emulator-test.py'
CI=runpy.run_path(str(D/'tv-ci-receipt.py'))
L=runpy.run_path(str(D/'tv-ci-lane.py'))
VERSION=CI['PLAYBACK_PROOF_VERSION']
GROUP=CI['PLAYBACK_PROOF_CASES']
STEPS=CI['PLAYBACK_PROOF_STEPS']
ABI='arm64-v8a'
WHO={'run':'904','attempt':'1','job':'android-test','source':'d'*40}

class Stop(Exception):pass

def require(v,message):
    if not v:raise Stop(message)

class Cases(unittest.TestCase):
    def project(self,mode='clean',*,budget=1120):
        invoked=[]
        with TemporaryDirectory() as tmp:
            own=Path(tmp); apk=own/'fixture.apk'; apk.write_bytes(b'not-real-apk'); receipt=CI['Receipt'](own/'receipt',WHO)
            receipt.start(regression=True,playback_proof=True)
            for step in CI['PHASES'][1:]:receipt.advance(step)
            def load(raw):
                name=Path(raw).name
                if name=='tv-ci-live-line.py':
                    def line(tv,vod,numeric,guide,primary,alternate,controls,report,note,**kw):
                        require(kw['version']==VERSION and kw['dpad'] is True and callable(controls),'DIRECTION_REQUIRED')
                        require(primary==b'A' and alternate==b'B' and 155<=kw['deadline']-time.monotonic()<=156,'LINE_REAL_SCOPE')
                        invoked.append(GROUP[0]); chain=STEPS[GROUP[0]]
                        for label in chain[:1] if mode=='line-fails' else chain:report(label)
                        if mode=='line-fails':raise Stop('LINE_CONTROL_NOT_ACTIVATED')
                        return True
                    return {'run':line,'make_alternate':lambda:b'B'}
                if name=='tv-ci-speed-capture.py':return {'fixture':lambda _path:b'A'}
                if name=='tv-ci-resource-runtime.py':
                    def sample(tv,report,*,seconds,isolated):
                        actual=tv['REPORT'].load()
                        require(isolated is True and 340<=seconds<=370 and actual['v']==VERSION and
                                actual['phase']=='ANDROID_READY' and actual['tests'][ABI]['install']=='VERIFIED' and
                                actual['tests'][ABI]['cases'][GROUP[1]]=='STARTED','RESOURCE_OWNERSHIP_REQUIRED')
                        invoked.append(GROUP[1]); chain=STEPS[GROUP[1]][:-1]
                        if mode=='no-witness':return None
                        for label in chain[:2] if mode=='sample-partial' else chain:report(label)
                        return {'growth':'N04_PERSISTENT_HOSTED_UPWARD_TREND',
                                'noisy':'N04_SETTLED_HOSTED_TREND_NOT_DISTINGUISHABLE',
                                'sample-partial':None}.get(mode,'N04_BOUNDED_HOSTED_SAMPLE_NO_UPWARD_TREND')
                    return {'run':sample}
                if name in ('tv-ci-vod.py','tv-ci-live-number.py','tv-ci-live-guide.py'):return {}
                raise AssertionError('wrong lane: '+name)
            @contextmanager
            def helper(*_):
                invoked.append('controls')
                try:yield lambda *_:True
                finally:invoked.append('controls-removed')
            def shell(*argv,**_):
                if argv==('dumpsys','activity','lastanr'):return ''
                if argv==('pm','clear','com.fongmi.android.tv'):
                    invoked.append('cleared');return 'Success'
                raise AssertionError(argv)
            def adb(*argv,**_):
                if argv==('uninstall','com.fongmi.android.tv'):
                    invoked.append('removed');return 'Success'
                if argv[:1]==('logcat',):return ''
                raise AssertionError(argv)
            def installed(abi,path,sha):self.assertEqual((abi,path,sha),(ABI,apk,'b'*64))
            def forbidden(*a,**k):raise AssertionError('unrelated, or old diagnostics')
            env=dict(CI=CI,REPORT=receipt,PKG='com.fongmi.android.tv',MEDIA={'helper':helper},Stop=Stop,
                     require=require,shell=shell,adb=adb,package_info=installed,start=lambda:None,re=re,sp=subprocess,
                     ET=SimpleNamespace(ParseError=LookupError),time=time,Path=Path,__file__=str(RUN),
                     runpy=SimpleNamespace(run_path=load),failure_codes=lambda *_:(),manifest=forbidden,
                     resume_suite=forbidden,draft_suite=forbidden,media_suite=forbidden,clean_activity=forbidden)
            [batch]=[n for n in parse(RUN.read_text()).body if isinstance(n,FunctionDef) and n.name=='batch']
            exec(compile(Module([batch],[]),'PLAYBACK_PROOF_EXACT_RUNNER','exec'),env)
            out=StringIO()
            with redirect_stdout(out):result=env['batch'](ABI,apk,own,'b'*64,regression=({},time.monotonic()+budget))
            receipt.finish()
            current=receipt.load()
            self.assertEqual(invoked[-1],'removed')
            self.assertLessEqual(len(CI['encode'](current)),8192)
            return current,invoked,result,out.getvalue()

    def test_real_exact_batch_two_normal_cases_only(self):
        body,seen,failed,_=self.project()
        self.assertEqual([s for s in seen if s in GROUP],list(GROUP))
        self.assertEqual(seen.count('cleared'),2)
        self.assertEqual(seen.count('controls'),1)
        self.assertEqual(failed,[])
        self.assertEqual(body['final'],'VERIFIED_TV_ARM64_LINE_PLAYBACK_STABILITY')
        self.assertEqual(body['tests'][ABI]['proof'],{k:list(v) for k,v in STEPS.items()})

    def test_truthful_partial_noisy_or_upward_never_a_pass(self):
        for mode,n,flag in [('growth',6,'N04_PERSISTENT_HOSTED_UPWARD_TREND'),
                            ('noisy',6,'N04_SETTLED_HOSTED_TREND_NOT_DISTINGUISHABLE'),
                            ('sample-partial',2,'N04_RUNTIME_WITNESS_INCOMPLETE'),
                            ('no-witness',0,'NOT_RUN')]:
            with self.subTest(mode=mode):
                body,_,failed,log=self.project(mode)
                self.assertEqual(failed,[GROUP[1]])
                r=body['tests'][ABI];self.assertEqual(r['cases'][GROUP[0]],'VERIFIED')
                self.assertEqual(r['cases'][GROUP[1]],'NOT_RUN' if n==0 else 'ASSERTION_NOT_MET')
                self.assertEqual(len(r['proof'].get(GROUP[1],[])),n)
                self.assertIn(flag,log)

    def test_line_failure_independent_and_budget_not_run(self):
        b,seen,f,_=self.project('line-fails')
        self.assertEqual(f,[GROUP[0]]);self.assertIn(GROUP[1],seen)
        self.assertEqual(b['tests'][ABI]['proof'][GROUP[0]],list(STEPS[GROUP[0]][:1]))
        for elapsed,ran in [(550,[GROUP[1]]),(369,[])]:
            body,seen,_,_=self.project(budget=elapsed)
            self.assertEqual([s for s in seen if s in GROUP],ran)
            self.assertEqual(body['tests'][ABI]['cases'][GROUP[0]],'NOT_RUN')

    def test_exact_marker_and_scoped_existing_workflow(self):
        project=D.parent.parent
        raw=b'mode=full\nscope=tv-playback-proof\nrun=20261218t175900z-01\n'
        self.assertTrue(L['tv_regression_marker'](raw))
        for bad in (raw.replace(b'-01',b'-00'),raw+b'scope=tv-settings-subtitle\n',raw.replace(b'full',b'synthetic-media')):
            self.assertFalse(L['tv_regression_marker'](bad))
        self.assertNotEqual(CI['case_order'](34),GROUP)
        self.assertEqual(CI['case_order'](35),GROUP)
        flow=(project/'.github/workflows/fingmi593-tv-test.yml').read_text()
        self.assertIn("paths: ['.ac/fingmi593-tv-test']",flow)
        self.assertNotIn('workflow_dispatch:',flow)
        host=flow.split("if grep -Fxq 'scope=tv-playback-proof' .ac/fingmi593-tv-test; then",1)[1].split('exit 0',1)[0]
        self.assertNotRegex(host,r'xray|diagnostic|deploy|release|upload|sign')
        self.assertIn('test-tv-ci-playback-proof-plan.py',host)
        self.assertRegex(flow,r'comments-storage\|playback-proof(?:\|subtitle-offset)?\).*\n +bash scripts/xray-android-repro/check-tv.sh --stage-package')

if __name__=='__main__':unittest.main(verbosity=2)
