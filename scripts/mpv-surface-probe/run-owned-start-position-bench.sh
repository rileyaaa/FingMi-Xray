#!/usr/bin/env bash
# Source-only regression for the owned adapter, not an APK, TV or release test.
# Inputs are existing trusted local artifacts; this script never downloads.
set -euo pipefail
if [[ $# != 7 || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
    echo "usage: $0 JDK21 ANDROID37_JAR COMMON_AAR DATASOURCE_AAR ANDROID_ALL_JAR GUAVA_JAR VERIFIED_MPV_PRODUCER" >&2
    exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2")
common=$(realpath -e -- "$3"); data=$(realpath -e -- "$4")
android=$(realpath -e -- "$5"); guava=$(realpath -e -- "$6"); mpv=$(realpath -e -- "$7")
here=$(cd "$(dirname "$0")" && pwd); root=$(cd "$here/../.." && pwd)
verify() { printf '%s  %s\n' "$1" "$2" | sha256sum -c --status; }
verify bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$sdk"
verify 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$common"
verify 490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b "$data"
verify 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$android"
verify 958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$guava"
verify f80794196a7fa9f58e473b594a05483303485b9c1db38d9d49fd59af0fbc82bb "$mpv/linux-host/prefix/lib/libmpv.so.2"
verify 4f320ee51c391d5cf946b7830f8b855fa553c4387f713417ad681f625e81b71b "$mpv/ffmpeg/linux-host/libffmpeg.so"
hdr="$mpv/src/mpv-0.41.0/include"
verify 3c073236a09cb456c6e80587d5523c8771c32fb22ca014e0f99cc3d43905b75c "$hdr/mpv/client.h"
verify 188e58b6d14383e15a5dffdc4ecebbdfbf2e412b9c099ff21b571f747a8ce32d "$hdr/mpv/stream_cb.h"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/fingmi593-start-bench.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
unzip -p "$common" classes.jar > "$tmp/common.jar"
unzip -p "$data" classes.jar > "$tmp/data.jar"
cp="$tmp/common.jar:$tmp/data.jar:$guava"
cat > "$tmp/MpvProgressiveStreamHostTest.java" <<'JAVA'
package com.fingmi593.tv;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicInteger;

// Uses the already checked-in native host initializer and property observer, but no second event reader.
public final class MpvProgressiveStreamHostTest {
    private static native long initializedPlayer();
    private static native void destroyUnadopted(long handle);
    private static native double boundProperty(long handle, int property);
    private static final int RATE = 32000;

    private static byte[] wave(int seconds){
        int count = seconds * RATE * 2;
        ByteBuffer out = ByteBuffer.allocate(44 + count).order(ByteOrder.LITTLE_ENDIAN);
        out.put("RIFF".getBytes(StandardCharsets.US_ASCII)).putInt(36 + count)
            .put("WAVEfmt ".getBytes(StandardCharsets.US_ASCII)).putInt(16)
            .putShort((short)1).putShort((short)1).putInt(RATE).putInt(RATE*2)
            .putShort((short)2).putShort((short)16).put("data".getBytes(StandardCharsets.US_ASCII)).putInt(count);
        for(int i=0;i<count/2;i++) out.putShort((short)((i%65)*160-5000));
        return out.array();
    }

    private static MpvProgressiveInput media(int seconds, AtomicInteger leases) {
        byte[] bytes = wave(seconds);
        DataSpec ds=new DataSpec.Builder().setUri("memory://start-bench/owned.wav").setLength(bytes.length).build();
        return new MpvProgressiveInput(()-> {
            leases.incrementAndGet();
            ByteArrayDataSource reader=new ByteArrayDataSource(bytes);
            return new MpvProgressiveInput.SourceLease(){
                @Override public long open(DataSpec q) throws IOException {return reader.open(q);}
                @Override public int read(byte[] b,int a,int n) throws IOException {return reader.read(b,a,n);}
                @Override public Uri getUri(){return reader.getUri();}
                @Override public void addTransferListener(TransferListener listener){reader.addTransferListener(listener);}
                @Override public void close(){reader.close();}
                @Override public void abort(){/* Memory reads do not block; owner gate revokes through exact request. */}
            };
        },ds,()->true,true);
    }

    private static void check(boolean value,String message){if(!value)throw new AssertionError(message);}
    private static long settled(MpvOwnedBridge b,long raw,long request,double want,double length) {
        long until=System.nanoTime()+4_000_000_000L;
        double pos=Double.NaN;
        while(System.nanoTime()<until){
            b.pollOwnedEvent(25);
            long entry=b.readyEntry(request);
            if(entry<=0)continue;
            pos=boundProperty(raw,4);
            if(Math.abs(pos-want)<0.08&&Math.abs(boundProperty(raw,3)-length)<0.08&&b.readyEntry(request)==entry)return entry;
        }
        throw new AssertionError("owned request "+request+" expected start "+want+" but was "+pos);
    }

    public static void main(String[] args) throws Exception {
        System.load(args[0]);System.load(args[1]);
        long raw=initializedPlayer();
        check(raw!=0,"expected actual source-built MPV");
        var offer=new MpvOwnedBridge.Initialization(raw);
        try(var owner=MpvOwnedBridge.adopt(offer)){
            var pending=new AtomicInteger();
            boolean legacy=args[2].equals("legacy");
            check(owner.load(media(8,new AtomicInteger()),1)>=0,"old default loader not available");
            long first=settled(owner,raw,1,0,8);
            var next=media(6,pending);
            check(owner.loadAt(next,2,-1)==-4 && pending.get()==0,"negative offset consumed source");
            var result=owner.loadAt(next,2,3275);
            if(legacy){
                check(result==MpvProgressiveInput.MPV_UNSUPPORTED && pending.get()==0 &&
                    settled(owner,raw,1,0,8)==first,"missing positional export changed request or active lease");
                check(owner.loadAt(next,2,C.TIME_UNSET)>=0,"default retry must accept the same request ID");
                check(settled(owner,raw,2,0,6)==first+1,"default retry did not create exactly next entry");
            } else {
                check(result>=0,"strict start extension required");
                check(owner.readyEntry(1)==0 && settled(owner,raw,2,3.275,6)==first+1,"position request opened twice or outlived prior lease");
                check(owner.loadAt(media(8,new AtomicInteger()),3,0)>=0,"strict zero failed");
                check(settled(owner,raw,3,0,8)==first+2,"start position leaked to next owned entry");
            }
            check(pending.get()>0,"real Media3 source did not open");
            System.out.println("PASS owned start bench ("+args[2]+")");
        } finally {
            long unadopted=offer.takeUnadopted();
            if(unadopted!=0)destroyUnadopted(unadopted);
        }
    }
}
JAVA
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I"$jdk/include" -I"$jdk/include/linux" \
    "$here/progressive-host-properties.c" -o "$tmp/properties.so"
"$jdk/bin/javac" --release 17 -cp "$sdk:$cp" -h "$tmp" -d "$tmp/classes" "$tmp/MpvProgressiveStreamHostTest.java" \
    "$root/app/src/leanback/java/com/fingmi593/tv/"{MpvOwnedBridge,MpvProgressiveInput}.java
lib="$mpv/linux-host/prefix/lib"
for mode in paired legacy;do
    # The legacy control hides only the new name; all old production JNI paths are still real.
    map="global: Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_*; Java_com_fingmi593_tv_MpvOwnedBridge_*; local: *;"
    if [[ $mode == legacy ]];then
        map="global: Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_*; Java_com_fingmi593_tv_MpvOwnedBridge_*; local: Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadAt; *;"
    fi
    printf '{ %s };\n' "$map" > "$tmp/visibility.map"
    c++ -std=c++17 -shared -fPIC -O2 -Wall -Wextra -Werror -I"$jdk/include" -I"$jdk/include/linux" -I"$hdr" \
        -include "$tmp/com_fingmi593_tv_MpvOwnedBridge.h" "$here/"{MpvProgressiveStreamHost.cpp,MpvAndroidOwnedBinding.cpp,MpvOwnedBridgeJni.cpp} \
        -Wl,-z,defs,--version-script="$tmp/visibility.map" -L"$lib" -lmpv -o "$tmp/$mode.so"
    if [[ $mode == paired ]]; then
        nm -D --defined-only "$tmp/$mode.so" | grep -E 'Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadAt$'
    elif nm -D --defined-only "$tmp/$mode.so"|grep -q 'Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadAt$';then
        echo 'Legacy negative control unexpectedly exposes the strict extension' >&2; exit 3
    fi
    env LD_LIBRARY_PATH="$lib:$mpv/ffmpeg/linux-host" timeout -k 2 20 python3 -I "$here/progressive-host-no-inet.py" \
        "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$cp" com.fingmi593.tv.MpvProgressiveStreamHostTest \
        "$tmp/properties.so" "$tmp/$mode.so" "$mode"
done
