#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local JDK package-layout and routing parity, not an AGP or Android runtime test."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, hashlib, zipfile
base=Path(__file__).resolve().parent
new_source=(base/'IsoDiscPreparation.java').read_bytes()
old_source=new_source.replace(b'package androidx.media3.exoplayer.source.iso;', b'package androidx.media3.exoplayer.iso;', 1)
def blob(raw):
    return hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()
assert blob(new_source)=='ac036d0026df065ab343161fd1cda8c9fc70f94a'
assert blob(old_source)=='f9c2c17535941c3399c9c5dcd225036b9e5a5327'
fixtures={
'androidx/annotation/Nullable.java':'package androidx.annotation; public @interface Nullable {}',
'androidx/media3/common/util/UnstableApi.java':'package androidx.media3.common.util; public @interface UnstableApi {}',
'androidx/media3/common/C.java':'package androidx.media3.common; public final class C { public static final String SSAI_SCHEME="ssai"; }',
'androidx/media3/common/MimeTypes.java':'package androidx.media3.common; public final class MimeTypes { public static final String VIDEO_ISO="video/x-iso", APPLICATION_EXTERNALLY_LOADED_IMAGE="application/x-image-uri"; }',
'android/net/Uri.java':'package android.net; public final class Uri { public final String scheme,path; public Uri(String s,String p){scheme=s;path=p;} public String getScheme(){return scheme;} }',
'androidx/media3/common/FileTypes.java':'package androidx.media3.common; import android.net.Uri; public final class FileTypes { public static final int ISO=24; public static int inferFileTypeFromUri(Uri u){return u.path!=null && u.path.toLowerCase(java.util.Locale.ROOT).endsWith(".iso")?ISO:-1;} }',
'androidx/media3/common/MediaItem.java':'package androidx.media3.common; import android.net.Uri; public final class MediaItem { public final LocalConfiguration localConfiguration; public MediaItem(LocalConfiguration c){localConfiguration=c;} public static final class LocalConfiguration {public final Uri uri;public final String mimeType;public LocalConfiguration(Uri u,String m){uri=u;mimeType=m;}} }',
'androidx/media3/exoplayer/source/iso/Existing.java':'package androidx.media3.exoplayer.source.iso; public final class Existing {}',
}
def run(*args):return subprocess.check_output(list(map(str,args)),text=True).strip()
def inventory(p):
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        return {n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}
with TemporaryDirectory() as tmp:
    w=Path(tmp); fs=[]
    for n,s in fixtures.items():
        p=w/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s);fs.append(p)
    old=w/'oldsrc/IsoDiscPreparation.java';old.parent.mkdir();old.write_bytes(old_source)
    new=w/'newsrc/IsoDiscPreparation.java';new.parent.mkdir();new.write_bytes(new_source)
    for label,extra in [('baseline',[]),('old',[old]),('new',[new])]:
        dst=w/label;dst.mkdir();run('javac','--release','8','-d',dst,*fs,*extra);run('jar','--create','--file',w/(label+'.jar'),'-C',dst,'.')
    a,b,c=[inventory(w/(x+'.jar')) for x in ('baseline','old','new')]
    ac={n:v for n,v in a.items() if n.endswith('.class')};cc={n:v for n,v in c.items() if n.endswith('.class')}
    assert cc.keys()-ac.keys()=={'androidx/media3/exoplayer/source/iso/IsoDiscPreparation.class'} and all(cc[n]==v for n,v in ac.items())
    assert {n:v for n,v in a.items() if not n.endswith('.class')}=={n:v for n,v in c.items() if not n.endswith('.class')}
    bm={n:v for n,v in b.items() if not n.endswith('.class')};am={n:v for n,v in a.items() if not n.endswith('.class')}
    assert bm==dict(am, **{'androidx/media3/exoplayer/iso/':hashlib.sha256(b'').hexdigest()})
    print('PASS strict member equality with existing package; old package creates sole directory')
    # Separate test class uses the public actual relocated method and old method.
    p=w/'Parity.java';p.write_text('''import android.net.Uri; import androidx.media3.common.MediaItem;
import androidx.media3.exoplayer.source.iso.IsoDiscPreparation;
public class Parity { public static void main(String[] args){int n=0;
String[] schemes={null,"file","https","ssai"}, paths={null,"/disc.iso","/DISC.ISO","/clip.mp4","/disc.iso.bak","/"}, mimes={null,"video/x-iso","application/x-image-uri","video/mp4","VIDEO/X-ISO"};
for(String s:schemes)for(String p:paths)for(String m:mimes){MediaItem x=new MediaItem(new MediaItem.LocalConfiguration(new Uri(s,p),m)); if(IsoDiscPreparation.isIso(x)!=androidx.media3.exoplayer.iso.IsoDiscPreparation.isIso(x))throw new AssertionError();n++;}
MediaItem x=new MediaItem(null);if(IsoDiscPreparation.isIso(x)||androidx.media3.exoplayer.iso.IsoDiscPreparation.isIso(x))throw new AssertionError();System.out.println("PASS route parity "+(n+1));}}''')
    import os
    cp=os.pathsep.join(map(str,[w/'new.jar',w/'old.jar']));run('javac','--release','8','-cp',cp,'-d',w,p);print(run('java','-cp',str(w)+os.pathsep+cp,'Parity'))
    # Both public descriptors must agree, regardless of package.
    desc=lambda jar,name: run('javap','-classpath',jar,'-s','-public',name).split('descriptor: ')[1:]
    assert desc(w/'old.jar','androidx.media3.exoplayer.iso.IsoDiscPreparation')==desc(w/'new.jar','androidx.media3.exoplayer.source.iso.IsoDiscPreparation')
    print('PASS public method descriptor parity')
    # Old import cannot silently keep working after relocation.
    p.write_text('import androidx.media3.exoplayer.iso.IsoDiscPreparation; class Parity {}')
    q=subprocess.run(['javac','--release','8','-cp',str(w/'new.jar'),'-d',str(w),str(p)],capture_output=True,text=True)
    assert q.returncode!=0 and 'does not exist' in q.stderr
    print('PASS stale import rejected')
