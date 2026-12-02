#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay the exact projected selector method; all surrounding types are test doubles."""
import json
from pathlib import Path
import subprocess
import tempfile

PREFIX = r'''
import java.lang.annotation.*;
import java.util.*;
public class PeriodSelector {
  @Target(ElementType.TYPE_USE) @interface NullableType {}
  static class C { @Target(ElementType.TYPE_USE) @interface TrackType {} static final int TRACK_TYPE_NONE=0; }
  static final int SDK_INT=32, AUDIO_OFFLOAD_MODE_DISABLED=0;
  static class Util { static boolean isTv(Object context) { return true; } }
  static class SpatializerWrapper { SpatializerWrapper(Object c, Runnable r, Boolean tv) {} }
  static class Timeline {}
  static class MediaPeriodId {}
  static class MappedTrackInfo { int getRendererCount(){return 2;} int getRendererType(int i){return i+1;} }
  static class RendererConfiguration { static final RendererConfiguration DEFAULT=new RendererConfiguration(); }
  static class ExoTrackSelection { static class Definition {} }
  static class Pair<A,B> { A first; B second; static <A,B> Pair<A,B> create(A a,B b){Pair<A,B> p=new Pair<>();p.first=a;p.second=b;return p;} }
  static class AudioOffloadPreferences { int audioOffloadMode; }
  static class Parameters {
    boolean constrainAudioChannelCountToDeviceCapabilities, tunnelingEnabled, disableZero;
    Set<Integer> disabledTrackTypes=new HashSet<>();
    AudioOffloadPreferences audioOffloadPreferences=new AudioOffloadPreferences();
    boolean getRendererDisabled(int i){return disableZero && i==0;}
  }
  Thread playbackThread;
  Boolean deviceIsTV;
  Object context=new Object();
  SpatializerWrapper spatializer;
  final Parameters playerParameters=new Parameters();
  final List<Parameters> received=new ArrayList<>();
  int tunnelingCalls;
  void maybeInvalidateForAudioChannelCountConstraints(){}
  static <T> T checkNotNull(T p){return Objects.requireNonNull(p);}
  void applyTrackSelectionOverrides(MappedTrackInfo m,Parameters p,ExoTrackSelection.Definition[] d){received.add(p);}
  void applyLegacyRendererOverrides(MappedTrackInfo m,Parameters p,ExoTrackSelection.Definition[] d){received.add(p);}
  void applyRendererDisableOverrides(MappedTrackInfo m,Parameters p,ExoTrackSelection.Definition[] d){received.add(p);}
  void selectAllTracks(ExoTrackSelection.Definition[] d,MappedTrackInfo m,int[][][] f,int[] a,Parameters p){received.add(p);}
  static class Factory { ExoTrackSelection[] createTrackSelections(ExoTrackSelection.Definition[] d,Object b,MediaPeriodId i,Timeline t){return new ExoTrackSelection[]{new ExoTrackSelection(),new ExoTrackSelection()};} }
  final Factory trackSelectionFactory=new Factory();
  Object getBandwidthMeter(){return null;}
  void maybeConfigureRenderersForTunneling(MappedTrackInfo m,int[][][] f,RendererConfiguration[] c,ExoTrackSelection[] s){tunnelingCalls++;}
  void maybeConfigureRendererForOffload(Parameters p,MappedTrackInfo m,int[][][] f,RendererConfiguration[] c,ExoTrackSelection[] s){received.add(p);}
  final Pair<RendererConfiguration[],ExoTrackSelection[]> selectTracks(MappedTrackInfo mappedTrackInfo,int[][][] rendererFormatSupports,int[] rendererMixedMimeTypeAdaptationSupport,MediaPeriodId mediaPeriodId,Timeline timeline) {
'''
SUFFIX = r'''
  static void check(boolean ok,String message){if(!ok)throw new AssertionError(message);}
  void exercise(MediaPeriodId id, Parameters expected, boolean overridden){
    received.clear(); tunnelingCalls=0;
    Pair<RendererConfiguration[],ExoTrackSelection[]> p=selectTracks(new MappedTrackInfo(),null,null,id,new Timeline());
    check(received.size()==(overridden?8:7),"parameter consumer count");
    for(Parameters seen:received)check(seen==expected,"period parameter identity");
    check(tunnelingCalls==(overridden?1:0),"tunneling choice");
    check((p.first[0]==null)==overridden && (p.first[1]==null)==overridden,"renderer disable choices");
    check(!playerParameters.disableZero && playerParameters.disabledTrackTypes.isEmpty(),"global parameter isolation");
  }
  public static void main(String[] args){
    MediaPeriodId special=new MediaPeriodId(); Parameters local=new Parameters();
    local.disableZero=true;local.disabledTrackTypes.add(2);local.tunnelingEnabled=true;
    local.constrainAudioChannelCountToDeviceCapabilities=true;local.audioOffloadPreferences.audioOffloadMode=1;
    PeriodSelector base=new PeriodSelector();base.exercise(special,base.playerParameters,false);
    PeriodSelector custom=new PeriodSelector(){@Override protected Parameters resolveParametersForSelection(MappedTrackInfo m,MediaPeriodId i,Timeline t,Parameters p){return i==special?local:p;}};
    custom.exercise(special,local,true);check(custom.spatializer!=null,"resolved audio constraint consumed");
    custom.exercise(new MediaPeriodId(),custom.playerParameters,false);
    custom.exercise(special,local,true);
    PeriodSelector invalid=new PeriodSelector(){@Override protected Parameters resolveParametersForSelection(MappedTrackInfo m,MediaPeriodId i,Timeline t,Parameters p){return null;}};
    try{invalid.exercise(special,local,true);throw new AssertionError("null accepted");}catch(NullPointerException expected){check(invalid.received.isEmpty(),"invalid selection mutated stage");}
    System.out.println("PASS_PERIOD_SELECTION_EXACT_METHOD_REPLAY_JVM_DOUBLES_NO_ANDROID");
  }
}
'''


def run(body, expected):
    with tempfile.TemporaryDirectory(prefix='period-selection-') as d:
        root=Path(d); source=root/'PeriodSelector.java'
        source.write_text(PREFIX+body+SUFFIX,encoding='utf-8')
        subprocess.run(['javac','--release','8','-d',d,str(source)],check=True)
        result=subprocess.run(['java','-cp',d,'PeriodSelector'],capture_output=True,text=True)
        if expected is None:
            if result.returncode or 'PASS_PERIOD_SELECTION_EXACT_METHOD_REPLAY_JVM_DOUBLES_NO_ANDROID' not in result.stdout:
                raise RuntimeError(result.stdout+result.stderr)
            print(result.stdout.strip(),flush=True)
        else:
            if result.returncode == 0 or 'AssertionError: '+expected not in result.stderr:
                raise RuntimeError('negative control not rejected: '+result.stdout+result.stderr)
            print('PASS_PERIOD_SELECTION_NEGATIVE',expected,flush=True)


def verify(plan):
    row,=[r for r in json.loads(plan.read_text(encoding='utf-8'))['files'] if r['path'].endswith('/DefaultTrackSelector.java')]
    (old,body),=row['edits']
    if old.count('playerParameters')!=13 or body.count('playerParameters')!=1 or body.count('selectionParameters')!=14:
        raise RuntimeError('incomplete provider projection')
    run(body,None)
    run(body.replace('applyTrackSelectionOverrides(mappedTrackInfo, selectionParameters, definitions);','applyTrackSelectionOverrides(mappedTrackInfo, playerParameters, definitions);',1),'period parameter identity')
    run(body.replace('resolveParametersForSelection(mappedTrackInfo, mediaPeriodId, timeline, playerParameters)','playerParameters',1),'parameter consumer count')


if __name__=='__main__':
    verify(Path(__file__).resolve().with_name('port.json'))
