#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Execute the actual Java session, controller, accessor and worker with explicit test doubles."""
import hashlib
import pathlib
import subprocess
import sys
import tempfile

EXPECTED = {
    'MpvSubtitleSession.java': 'db825ef907759777423a7164e91d2b7ce2bbae79',
    'MpvTrackController.java': '14d262553dd271565b23023efd1ac24058a622f5',
    'MpvTrackSelectionApplier.java': 'b2866b2237554a3e1262192e75da296a3e6c58ff',
    'MpvPropertyAccessor.java': '2e1f5c0b7d33bdf9c35e3850adf9ebcf71ffe2c2',
    'TranscriptLoads.java': 'a6c8308cff020089ccd10e295de4caf8b79fb573',
    'SubtitleContent.java': 'a419149495c58dc03a1b1d2a04837be96f2095dd',
    'SubtitleOffsets.java': 'd6b899ae5b2b7f09e1d22074d38d464a24514845',
    'SubtitleSelectionState.java': '100bed8029c0f49bff5294ef0fc87746b9f0eeab',
    'SubtitleContentLoader.java': '6505967032b898ca5c1975215444ac0923604bb9',
    'MpvSubtitleContentLoader.java': '19c71a25becda4f3915aafa0e64fb0f99bd72a59',
}

def gitblob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

STUBS = {
 'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
 'androidx/media3/common/util/UnstableApi.java': 'package androidx.media3.common.util; public @interface UnstableApi {}',
 'android/net/Uri.java': '''package android.net;
public final class Uri { private final String s; private Uri(String s){this.s=s;} public static Uri parse(String s){return new Uri(s);}
 public String getScheme(){int i=s.indexOf(':');return i<0?null:s.substring(0,i);} public String toString(){return s;}
 public boolean equals(Object o){return o instanceof Uri && s.equals(o.toString());} public int hashCode(){return s.hashCode();}}''',
 'android/text/TextUtils.java': 'package android.text; public class TextUtils {public static String join(CharSequence d, Iterable<?> t){java.util.StringJoiner j=new java.util.StringJoiner(d);for(Object o:t)j.add(o.toString());return j.toString();}}',
 'androidx/media3/common/C.java': 'package androidx.media3.common; public final class C {public static final int TRACK_TYPE_TEXT=3,TRACK_TYPE_VIDEO=2,TRACK_TYPE_AUDIO=1,INDEX_UNSET=-1;}',
 'androidx/media3/common/Format.java': 'package androidx.media3.common; public final class Format {public final String id; public Format(String id){this.id=id;} public boolean equals(Object o){return o instanceof Format && id.equals(((Format)o).id);} public int hashCode(){return id.hashCode();}}',
 'androidx/media3/common/TrackGroup.java': '''package androidx.media3.common;
public final class TrackGroup {public final String id; public final int type; private final Format format;
 public TrackGroup(String id,int type,Format f){this.id=id;this.type=type;format=f;} public Format getFormat(int i){if(i!=0)throw new IndexOutOfBoundsException();return format;}
 public boolean equals(Object o){if(!(o instanceof TrackGroup))return false;TrackGroup g=(TrackGroup)o;return id.equals(g.id)&&type==g.type&&format.equals(g.format);} public int hashCode(){return id.hashCode();}}''',
 'androidx/media3/common/Tracks.java': '''package androidx.media3.common; import java.util.*;
public final class Tracks {public static final Tracks EMPTY=new Tracks(Collections.emptyList());private final List<Group> groups;
 public Tracks(List<Group> groups){this.groups=new ArrayList<>(groups);} public List<Group> getGroups(){return groups;}
 public boolean equals(Object o){return o instanceof Tracks&&groups.equals(((Tracks)o).groups);} public int hashCode(){return groups.hashCode();}
 public boolean containsType(int t){return groups.stream().anyMatch(g->g.getType()==t);} public boolean isTypeSelected(int t){return groups.stream().anyMatch(g->g.getType()==t&&g.selected);}
 public static final class Group {public final int length=1;private final TrackGroup group;private final boolean selected;
 public Group(TrackGroup g,boolean s){group=g;selected=s;}public int getType(){return group.type;}public TrackGroup getMediaTrackGroup(){return group;}
 public boolean isTrackSupported(int i){return true;} public Group copyWithId(String id){return new Group(new TrackGroup(id,group.type,group.getFormat(0)),selected);}
 public Group copyWithMediaTrackGroup(TrackGroup g){return new Group(g,selected);} public boolean equals(Object o){return o instanceof Group&&group.equals(((Group)o).group)&&selected==((Group)o).selected;}public int hashCode(){return group.hashCode();}}}''',
 'androidx/media3/common/TrackSelectionOverride.java': '''package androidx.media3.common; import java.util.*;
public final class TrackSelectionOverride {public final TrackGroup mediaTrackGroup;public final List<Integer> trackIndices;
 public TrackSelectionOverride(TrackGroup g,int i){this(g,Collections.singletonList(i));}public TrackSelectionOverride(TrackGroup g,List<Integer> i){mediaTrackGroup=g;trackIndices=i;}
 public int getType(){return mediaTrackGroup.type;}public boolean equals(Object o){return o instanceof TrackSelectionOverride&&mediaTrackGroup.equals(((TrackSelectionOverride)o).mediaTrackGroup)&&trackIndices.equals(((TrackSelectionOverride)o).trackIndices);}public int hashCode(){return mediaTrackGroup.hashCode();}}''',
 'androidx/media3/common/TrackSelectionParameters.java': '''package androidx.media3.common; import java.util.*;
public final class TrackSelectionParameters {public static final TrackSelectionParameters DEFAULT=new TrackSelectionParameters();
 public final List<String> preferredVideoLanguages=Collections.emptyList(),preferredAudioLanguages=Collections.emptyList(),preferredTextLanguages=Collections.emptyList();
 public final Set<Integer> disabledTrackTypes=new HashSet<>();public final Map<TrackGroup,TrackSelectionOverride> overrides=new LinkedHashMap<>();
 public Builder buildUpon(){return new Builder(this);} public static final class Builder{private final TrackSelectionParameters p=new TrackSelectionParameters();
 Builder(TrackSelectionParameters old){p.disabledTrackTypes.addAll(old.disabledTrackTypes);p.overrides.putAll(old.overrides);} public Builder setOverrideForType(TrackSelectionOverride o){p.overrides.values().removeIf(x->x.getType()==o.getType());p.overrides.put(o.mediaTrackGroup,o);return this;} public TrackSelectionParameters build(){return p;}}}''',
 'androidx/media3/common/MediaItem.java': '''package androidx.media3.common; import java.util.*; import android.net.Uri;
public final class MediaItem {public final String name;public final LocalConfiguration localConfiguration;public MediaItem(String n,SubtitleConfiguration... s){name=n;localConfiguration=new LocalConfiguration(Arrays.asList(s));}
 public static final class LocalConfiguration{public final List<SubtitleConfiguration> subtitleConfigurations;LocalConfiguration(List<SubtitleConfiguration> s){subtitleConfigurations=s;}}
 public static final class SubtitleConfiguration{public final Uri uri;public SubtitleConfiguration(Uri u){uri=u;}}}''',
 'androidx/media3/mpvplayer/nativebridge/MpvNativeState.java': 'package androidx.media3.mpvplayer.nativebridge; public final class MpvNativeState {public boolean initialized=true;public boolean isInitialized(){return initialized;}}',
 'androidx/media3/mpvplayer/nativebridge/MpvConstants.java': 'package androidx.media3.mpvplayer.nativebridge; public class MpvConstants {public static final String VALUE_AUTO="auto",VALUE_NO="no";}',
 'androidx/media3/mpvplayer/util/MpvUtil.java': 'package androidx.media3.mpvplayer.util; public final class MpvUtil {public static String formatDouble(double d){return Double.toString(d);}}',
 'androidx/media3/mpvplayer/nativebridge/MpvClient.java': '''package androidx.media3.mpvplayer.nativebridge; import java.util.*;
public final class MpvClient {public final Map<String,Object> values=new HashMap<>();public final List<String> commands=new ArrayList<>();public long accepted;public boolean allow=true;
 public Integer getPropertyInt(String p){return (Integer)values.get(p);}public Boolean getPropertyBoolean(String p){return (Boolean)values.get(p);}public String getPropertyString(String p){return (String)values.get(p);}
 public Double getPropertyDouble(String p){return (Double)values.get(p);}public byte[] getPropertyByteArray(String p){return null;}
 public void setPropertyString(String p,String v){commands.add(p+"="+v);}public void setPropertyInt(String p,int v){setPropertyString(p,""+v);} public void setPropertyDouble(String p,double v){setPropertyString(p,""+v);}public void setOptionString(String p,String v){setPropertyString(p,v);}
 boolean isLoadedEntry(long e){return e==accepted;}public boolean command(String[] c){if(!allow)return false;commands.add(c[1]+"="+c[2]);return true;}}''',
 # Native snapshots are deliberately injected; the fixed mapper/reader are separately
 # exact-projected and must compile in the real AAR gate, not inferred from this stub.
 'androidx/media3/mpvplayer/trackselection/MpvTrackReader.java': 'package androidx.media3.mpvplayer.trackselection; import androidx.media3.common.Tracks;import androidx.media3.mpvplayer.nativebridge.MpvPropertyAccessor; final class MpvTrackReader {MpvTrackReader(MpvPropertyAccessor p){} Tracks read(){throw new AssertionError("native reader is not exercised by this fixture");}}',
 'androidx/media3/mpvplayer/trackselection/MpvTrackMapper.java': 'package androidx.media3.mpvplayer.trackselection; final class MpvTrackMapper {static int parseTrackId(String id){try{return Integer.parseInt(id);}catch(Exception e){return -1;}} static String getTrackProperty(int t){return t==3?"sid":t==2?"vid":"aid";}static String getTrackLanguageProperty(int t){return t==3?"slang":t==2?"vlang":"alang";}}',
 'androidx/media3/mpvplayer/trackselection/SessionContract.java': '''package androidx.media3.mpvplayer.trackselection;
import android.net.Uri;import androidx.media3.common.*;import androidx.media3.common.text.*;import androidx.media3.mpvplayer.nativebridge.*;
import java.util.*;import java.util.concurrent.*;import java.util.concurrent.atomic.*;
public final class SessionContract {
 static final String A="https://example.invalid/sub-a.srt", B="file:///sub-b.srt", CURI="https://example.invalid/sub-c.srt";
 static final long E=4294967300L; static final String SECOND="file-local-options/secondary-sid=";
 static final SubtitleOffsets ZERO=SubtitleOffsets.ZERO; static int checks;
 static void ok(boolean c,String message){if(!c)throw new AssertionError(message);checks++;}
 static void await(CountDownLatch l)throws Exception{if(!l.await(3,TimeUnit.SECONDS))throw new AssertionError("timeout");}
 static SubtitleContent value(String s){SubtitleContent.Builder b=new SubtitleContent.Builder(8,1000);b.add(100000,200000,s,false);return b.build();}
 static MediaItem item(String name){return new MediaItem(name,new MediaItem.SubtitleConfiguration(Uri.parse(A)),new MediaItem.SubtitleConfiguration(Uri.parse(B)));}
 static final class Fixture implements AutoCloseable {
  final MpvClient client=new MpvClient();final MpvNativeState nativeState=new MpvNativeState();final MpvPropertyAccessor properties=new MpvPropertyAccessor(client,nativeState);
  final MpvTrackController controller=new MpvTrackController(new MpvTrackController.Host(){public boolean isInitialized(){return true;}public void resetRenderedFirstFrame(){}},properties);
  long entry=E;String third=CURI;
  void source(MediaItem item,long e){controller.clear();controller.beginSubtitleSource(item);controller.onSubtitleStartFile();entry=e;client.accepted=e;client.values.put("playlist-playing-pos",0);client.values.put("playlist/0/id",""+e);client.values.put("playlist/0/playing",true);client.values.put("options/secondary-sid","no");slots(1,2);controller.onFileLoaded();refresh();}
  String external(int i){return i==1?A:i==2?B:third;}
  void slots(int a,int b){client.values.put("sid",a);client.values.put("secondary-sid",b);client.values.put("track-list/count",3);for(int i=1;i<=3;i++){String p="track-list/"+(i-1)+"/";client.values.put(p+"id",i);client.values.put(p+"type","sub");client.values.put(p+"external",external(i)!=null);client.values.put(p+"external-filename",external(i));}slot("current-tracks/sub/",a,0);slot("current-tracks/sub2/",b,1);}
  void slot(String p,int id,int order){client.values.put(p+"id",id);client.values.put(p+"main-selection",order);client.values.put(p+"external",id>0&&external(id)!=null);client.values.put(p+"external-filename",id>0?external(id):null);}
  void refresh(){List<Tracks.Group> g=new ArrayList<>();for(int i=1;i<=3;i++)g.add(new Tracks.Group(new TrackGroup(MpvSubtitleSession.nativeGroupId(entry,i,external(i)),3,new Format(""+i)),false));controller.updateTracks(new Tracks(g));}
  TrackSelectionOverride choice(int id){for(Tracks.Group g:controller.getTracks().getGroups())if(g.getMediaTrackGroup().getFormat(0).id.equals(""+id))return new TrackSelectionOverride(g.getMediaTrackGroup(),0);throw new AssertionError("missing choice");}
  SubtitleContent content(TrackSelectionOverride c,SubtitleOffsets o){return controller.getSubtitleContentForSelection(c,o);}
  SubtitleContent waitFor(TrackSelectionOverride c,SubtitleOffsets o)throws Exception{long end=System.nanoTime()+TimeUnit.SECONDS.toNanos(3);SubtitleContent r;do{r=content(c,o);if(r.state!=SubtitleContent.State.LOADING)return r;Thread.sleep(5);}while(System.nanoTime()<end);throw new AssertionError("loader timeout");}
  SubtitleSelectionState state(){return controller.getSubtitleSelectionState();}public void close(){controller.closeSubtitleSession();}
 }
 public static void main(String[] args)throws Exception{
  try(Fixture f=new Fixture()){
   f.source(item("one"),E);ok(f.properties.ownedPlayingEntry()==E,"int64 native owner");
   TrackSelectionOverride a=f.choice(1),b=f.choice(2),c=f.choice(3);
   ok(f.state().isPrimary(a)&&f.state().isActiveSecondary(b),"actual slots independent of selected flags");
   ok(!f.state().secondaryCandidates.contains(a)&&f.state().secondaryCandidates.contains(c),"eligible choices");
   f.controller.setSecondaryTextTrackAutoSelectionEnabled(false);ok(f.client.commands.get(f.client.commands.size()-1).equals(SECOND+"no"),"manual mode");
   f.controller.setSecondaryTextTrackSelectionOverride(c);ok(f.client.commands.get(f.client.commands.size()-1).equals(SECOND+"3"),"file-local write");
   ok(f.state().isActiveSecondary(b)&&c.equals(f.state().requestedSecondarySelection),"no optimistic readback");
   int n=f.client.commands.size();f.controller.setSecondaryTextTrackSelectionOverride(a);ok(f.client.commands.size()==n,"duplicate primary rejected");
   f.client.allow=false;f.controller.setSecondaryTextTrackSelectionOverride(b);ok(c.equals(f.state().requestedSecondarySelection),"queue rejection preserves request");f.client.allow=true;
   f.slots(1,3);f.refresh();ok(f.state().isActiveSecondary(c),"confirmed switch");
   f.client.values.put("current-tracks/sub2/main-selection",0);ok(f.state().equals(SubtitleSelectionState.EMPTY),"wrong slot rejected");f.slots(1,2);f.refresh();
   f.controller.resetSecondaryTextTrackSelection();ok(f.client.commands.get(f.client.commands.size()-1).equals(SECOND+"no"),"native default restoration");
   f.controller.setSecondaryTextTrackAutoSelectionEnabled(true);ok(f.client.commands.get(f.client.commands.size()-1).equals(SECOND+"auto"),"native auto");
   f.client.commands.clear();f.controller.setParameters(TrackSelectionParameters.DEFAULT.buildUpon().setOverrideForType(b).build());
   ok(f.client.commands.equals(Arrays.asList(SECOND+"no","sid=2")),"clear secondary before selecting as primary");
   f.slots(2,-2);f.refresh();ok(f.state().isPrimary(b)&&f.state().activeSecondarySelection==null,"confirmed primary switch");
   f.slots(2,1);f.refresh();f.client.commands.clear();f.controller.setParameters(TrackSelectionParameters.DEFAULT.buildUpon().setOverrideForType(new TrackSelectionOverride(b.mediaTrackGroup,Collections.emptyList())).build());
   ok(f.client.commands.equals(Arrays.asList(SECOND+"no","sid=1")),"promotion commands in order");
   f.slots(1,-2);f.refresh();ok(f.state().secondaryPromotedToPrimary&&f.state().isPrimary(a),"confirmed promotion");
   f.client.accepted=0;n=f.client.commands.size();f.controller.setSecondaryTextTrackSelectionOverride(c);ok(f.state().equals(SubtitleSelectionState.EMPTY)&&f.client.commands.size()==n,"unknown owner fail closed");
   f.client.accepted=E;f.client.values.put("playlist/0/playing",false);ok(f.properties.ownedPlayingEntry()==0,"not playing rejected");
  }
  try(Fixture f=new Fixture()){
   AtomicInteger reads=new AtomicInteger();f.controller.setSubtitleContentLoader((item,uri,format)->{reads.incrementAndGet();return value(item.name+":"+uri);});
   f.source(item("one"),E);TrackSelectionOverride a=f.choice(1),b=f.choice(2);ok(f.content(a,ZERO).state==SubtitleContent.State.UNSUPPORTED&&reads.get()==0,"panel disabled");
   f.controller.setSubtitleContentEnabled(true);SubtitleOffsets offsets=new SubtitleOffsets(10,-20);
   SubtitleContent x=f.waitFor(a,offsets),y=f.waitFor(b,offsets);ok(x.entries.get(0).text.equals("one:"+A)&&y.entries.get(0).text.equals("one:"+B),"dual source association");
   ok(x.entries.get(0).startTimeUs==110000&&y.entries.get(0).startTimeUs==80000,"independent offsets");ok(f.waitFor(a,ZERO).entries.get(0).startTimeUs==100000&&reads.get()==2,"offset uses raw cache");
   f.slots(1,3);f.refresh();ok(f.content(f.choice(3),ZERO).state==SubtitleContent.State.UNSUPPORTED&&f.content(b,ZERO).state==SubtitleContent.State.UNSUPPORTED,"unapproved and deselected blocked");
   f.controller.addSubtitleSource(new MediaItem.SubtitleConfiguration(Uri.parse(CURI)));ok(f.waitFor(f.choice(3),ZERO).entries.get(0).text.equals("one:"+CURI),"host-added approved subtitle");
   f.third=A;f.slots(1,3);f.refresh();ok(f.content(f.choice(1),ZERO).state==SubtitleContent.State.UNSUPPORTED,"ambiguous native streams rejected");
   f.third=null;f.slots(1,3);f.refresh();ok(f.content(f.choice(3),ZERO).state==SubtitleContent.State.UNSUPPORTED,"embedded unsupported without altering selection");
   f.third=CURI;f.source(item("two"),E+1);ok(f.content(a,ZERO).state==SubtitleContent.State.UNSUPPORTED&&!f.controller.canRetrySubtitleContent(a.mediaTrackGroup.getFormat(0)),"same URI old generation rejected");
   ok(f.waitFor(f.choice(1),ZERO).entries.get(0).text.equals("two:"+A),"same URI reload uses new item");
  }
  try(Fixture f=new Fixture()){
   CountDownLatch entered=new CountDownLatch(1),interrupted=new CountDownLatch(1),release=new CountDownLatch(1),finished=new CountDownLatch(1);
   f.controller.setSubtitleContentLoader((item,uri,format)->{if(item.name.equals("old")){entered.countDown();while(release.getCount()!=0){try{release.await();}catch(InterruptedException e){interrupted.countDown();}}finished.countDown();}return value(item.name);});
   f.controller.setSubtitleContentEnabled(true);f.source(item("old"),E);TrackSelectionOverride old=f.choice(1);ok(f.content(old,ZERO).state==SubtitleContent.State.LOADING,"delayed load");await(entered);
   f.source(item("new"),E+1);await(interrupted);ok(f.content(old,ZERO).state==SubtitleContent.State.UNSUPPORTED,"cancel on same URI change");
   TrackSelectionOverride current=f.choice(1);ok(f.waitFor(current,ZERO).entries.get(0).text.equals("new"),"replacement result");release.countDown();await(finished);Thread.sleep(30);
   ok(f.waitFor(current,ZERO).entries.get(0).text.equals("new"),"late cancelled callable rejected");
  }
  try(Fixture f=new Fixture()){
   AtomicInteger calls=new AtomicInteger();f.controller.setSubtitleContentLoader((item,uri,format)->calls.incrementAndGet()==1?SubtitleContent.ERROR:value("retry"));f.controller.setSubtitleContentEnabled(true);f.source(item("retry"),E);
   TrackSelectionOverride a=f.choice(1);Format format=a.mediaTrackGroup.getFormat(0);ok(f.waitFor(a,ZERO).state==SubtitleContent.State.ERROR&&f.controller.canRetrySubtitleContent(format),"actual error retry");
   f.refresh();ok(f.controller.canRetrySubtitleContent(format)&&!f.controller.canRetrySubtitleContent(new Format("1")),"stable exact format identity");f.controller.retrySubtitleContent(format);
   ok(f.waitFor(a,ZERO).entries.get(0).text.equals("retry")&&calls.get()==2,"retry replacement");
   f.controller.setSubtitleContentEnabled(false);ok(f.content(a,ZERO).state==SubtitleContent.State.UNSUPPORTED,"panel close");f.controller.setSubtitleContentEnabled(true);
   ok(f.waitFor(a,ZERO).entries.get(0).text.equals("retry")&&calls.get()==3,"panel reopen reload");
   f.controller.onSubtitleStartFile();ok(f.state().equals(SubtitleSelectionState.EMPTY)&&f.content(a,ZERO).state==SubtitleContent.State.UNSUPPORTED,"accepted start invalidates");
   f.controller.endSubtitleSource();ok(f.state().equals(SubtitleSelectionState.EMPTY),"end clears");
  }
  System.out.println("PASS mpv-subtitle-session checks="+checks+" (synthetic native properties/commands/track snapshots; actual controller/accessor/worker)");
 }
}''',
}

def main():
    root = pathlib.Path(sys.argv[1])
    inputs = []
    for name, expected in EXPECTED.items():
        path = root / name
        if gitblob(path.read_bytes()) != expected:
            raise SystemExit('identity drift: ' + name)
        inputs.append(str(path.resolve()))
    with tempfile.TemporaryDirectory(prefix='mpv-subtitle-contract-') as scratch:
        scratch = pathlib.Path(scratch)
        for name, source in STUBS.items():
            path = scratch / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source + '\n', encoding='utf-8')
            inputs.append(str(path))
        subprocess.run(['javac', '--release', '11', '-d', str(scratch / 'out'), *inputs], check=True)
        subprocess.run(['java', '-cp', str(scratch / 'out'), 'androidx.media3.mpvplayer.trackselection.SessionContract'], check=True, timeout=35)

if __name__ == '__main__':
    main()
