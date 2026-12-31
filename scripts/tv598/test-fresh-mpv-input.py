#!/usr/bin/env python3
"""Exact fresh-input preparation method, controlled ownership only; not Android."""
from pathlib import Path
import os,re,subprocess,tempfile
R=Path(__file__).resolve().parents[2]
s=(R/'tv/overrides/app/src/main/java/com/fingmi593/tv/MpvPlaybackWorker.java').read_text()
a=s.index('    static MpvProgressiveInput prepareInput(');b=s.index('\n    private MpvPlaybackWorker(',a)
method=s[a:b]
assert method.count('static MpvProgressiveInput prepareInput(')==1
assert 'var source = prepareInput(input, resume, owner);' in s and 'startMs > 0 ? resume.prepare' not in s
h='''import java.io.*;import java.util.concurrent.atomic.*;import java.util.function.*;
public class FreshInputCheck {
 static int checks;static void ok(boolean b){if(!b)throw new AssertionError();checks++;}
 interface PrepareResume {MpvProgressiveInput prepare(MpvProgressiveInput input)throws IOException;}
 static final class MpvProgressiveInput {
  final BooleanSupplier owner;final boolean seekable;boolean claimed;
  MpvProgressiveInput(BooleanSupplier o,boolean s){owner=o;seekable=s;}
  boolean belongsTo(BooleanSupplier o){return o==owner;}boolean maySubmitToNative(){return !claimed&&owner.getAsBoolean();}boolean declaredSeekable(){return seekable;}
 }
 @FunctionalInterface interface Throwing {void run()throws IOException;}
 static void denied(Throwing op)throws Exception {try{op.run();throw new AssertionError("accepted");}catch(IOException expected){checks++;}}
 METHOD
 public static void main(String[]args)throws Exception {
  var live=new AtomicBoolean(true);BooleanSupplier owner=live::get;var input=new MpvProgressiveInput(owner,false);var proven=new MpvProgressiveInput(owner,true);var calls=new AtomicInteger();
  PrepareResume proof=before->{ok(before==input);calls.incrementAndGet();return proven;};
  ok(prepareInput(input,proof,owner)==proven);ok(calls.get()==1);ok(!input.claimed&&!proven.claimed);
  ok(prepareInput(proven,before->{throw new AssertionError("re-probed proven input");},owner)==proven);
  ok(prepareInput(input,before->before,owner)==input); // unavailable proof stays sequential
  denied(()->prepareInput(input,before->null,owner));
  denied(()->prepareInput(input,before->new MpvProgressiveInput(()->true,true),owner));
  var claimed=new MpvProgressiveInput(owner,true);claimed.claimed=true;denied(()->prepareInput(input,before->claimed,owner));
  denied(()->prepareInput(claimed,before->{throw new AssertionError("claimed input probed");},owner));
  denied(()->prepareInput(null,proof,owner));
  live.set(false);denied(()->prepareInput(input,before->{throw new AssertionError("retired owner probed");},owner));live.set(true);
  denied(()->prepareInput(input,before->{live.set(false);return proven;},owner));live.set(true);
  denied(()->prepareInput(input,before->{throw new IOException("probe failure");},owner));
  ok(prepareInput(input,proof,owner)==proven);ok(calls.get()==2);
  System.out.println("TV598_FRESH_INPUT "+checks+" exact-method ownership checks; no Android/native claim");
 }
}
'''.replace(' METHOD',method)
with tempfile.TemporaryDirectory(prefix='tv598-fresh-input-') as d:
 p=Path(d)/'FreshInputCheck.java';p.write_text(h)
 subprocess.run(['javac','--release','17','-proc:none','-d',d,str(p)],check=True,timeout=30)
 subprocess.run(['java','-cp',d,'FreshInputCheck'],check=True,timeout=10)
reference=Path(os.environ.get('TV598_REFERENCE',str(R/'test-reference')))
old=reference/'scripts/media-source/test-tv-ci-mpv-resume.py'
assert old.is_file()
subprocess.run(['python3','-I','-B',str(old)],check=True,timeout=60)
print('TV598_EXISTING_RANGE_PROOF_AND_CANCEL_CONTROL_REUSED_NOT_ANDROID')
