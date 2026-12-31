"""Compile the actual TV input and cursor ownership code against a controlled DataSource."""
from pathlib import Path
import subprocess
import tempfile

here=Path(__file__).resolve().parent
stubs={
    "android/net/Uri.java": """
        package android.net;
        public record Uri(java.net.URI value) {
            public static Uri parse(String s) { return new Uri(java.net.URI.create(s)); }
            public String getScheme() { return value.getScheme(); }
        }
    """,
    "androidx/media3/common/C.java": """
        package androidx.media3.common;
        public final class C { public static final int LENGTH_UNSET=-1, RESULT_END_OF_INPUT=-1; }
    """,
    "androidx/media3/datasource/TransferListener.java": """
        package androidx.media3.datasource;
        public interface TransferListener {}
    """,
    "androidx/media3/datasource/DataSpec.java": """
        package androidx.media3.datasource;
        import android.net.Uri;
        import java.util.Map;
        public class DataSpec {
            public static final int FLAG_ALLOW_GZIP=1, HTTP_METHOD_GET=1;
            public final Uri uri;
            public final long position,length,uriPositionOffset=0;
            public final Object httpBody=null;
            public final int httpMethod=HTTP_METHOD_GET;
            public final Map<String,String> httpRequestHeaders=Map.of();
            DataSpec(Uri u,long p,long l){uri=u;position=p;length=l;}
            public boolean isFlagSet(int flag){return false;}
            public Builder buildUpon(){return new Builder().setUri(uri).setPosition(position).setLength(length);}
            public static class Builder {
                private Uri u; private long p,l=-1;
                public Builder setUri(Uri v){u=v;return this;}
                public Builder setUri(String v){return setUri(Uri.parse(v));}
                public Builder setPosition(long v){p=v;return this;}
                public Builder setLength(long v){l=v;return this;}
                public DataSpec build(){return new DataSpec(u,p,l);}
            }
        }
    """,
    "androidx/media3/datasource/DataSource.java": """
        package androidx.media3.datasource;
        import android.net.Uri;
        import java.io.IOException;
        import java.util.List;
        import java.util.Map;
        public interface DataSource {
            long open(DataSpec request) throws IOException;
            int read(byte[] bytes,int offset,int length) throws IOException;
            void close() throws IOException;
            Uri getUri();
            Map<String,List<String>> getResponseHeaders();
            void addTransferListener(TransferListener listener);
            interface Factory { DataSource createDataSource(); }
        }
    """,
    "com/fingmi593/tv/MpvPlaybackSlot.java": """
        package com.fingmi593.tv;
        import java.io.IOException;
        import java.util.function.BooleanSupplier;
        final class MpvPlaybackSlot {
            interface Input {
                MpvProgressiveInput bind(String uri,BooleanSupplier owner) throws IOException;
                MpvProgressiveInput resume(String uri,MpvProgressiveInput initial,BooleanSupplier owner) throws IOException;
                void cancelProbe();
            }
        }
    """,
    "com/fingmi593/tv/MpvTvResumeInputCheck.java": """
        package com.fingmi593.tv;
        import android.net.Uri;
        import androidx.media3.datasource.*;
        import java.io.IOException;
        import java.io.InterruptedIOException;
        import java.util.*;
        import java.util.concurrent.*;
        import java.util.concurrent.atomic.*;
        import java.util.function.BooleanSupplier;
        public final class MpvTvResumeInputCheck {
            private static final String URI="https://media.example.org/test.mkv";
            private static final long LENGTH=4096;
            private static void check(boolean ok,String why) { if(!ok) throw new AssertionError(why); }
            private static final class Origin implements DataSource.Factory {
                final List<DataSpec> commands=new ArrayList<>();
                Map<String,List<String>> offer=Map.of("content-range",List.of("bytes 1-1/4096"));
                final CountDownLatch blocked=new CountDownLatch(1);
                final AtomicInteger closes=new AtomicInteger(),bytes=new AtomicInteger();
                boolean conflict,waitForCancel,empty;
                public DataSource createDataSource(){
                    return new DataSource(){
                        private DataSpec current;
                        public long open(DataSpec s) throws IOException {
                            current=s;commands.add(s);
                            if(waitForCancel) {
                                blocked.countDown();
                                try{Thread.sleep(4000);}catch(InterruptedException stopped){throw new InterruptedIOException();}
                                throw new IOException("missed cancellation");
                            }
                            return s.length<0?LENGTH:s.length;
                        }
                        public int read(byte[] b,int offset,int n){
                            if(empty && current.length==1)return 0;
                            b[offset]=(byte)current.position;bytes.incrementAndGet();return 1;
                        }
                        public void close(){closes.incrementAndGet();}
                        public Uri getUri(){return current.uri;}
                        public Map<String,List<String>> getResponseHeaders() {
                            if(current.position==1 && current.length==1)return offer;
                            return Map.of("Content-Range",List.of("bytes "+current.position+"-4095/"+(conflict?4097:4096)));
                        }
                        public void addTransferListener(TransferListener t){}
                    };
                }
            }
            private static void rejected(Map<String,List<String>> evidence,boolean empty) throws Exception {
                var origin=new Origin();origin.offer=evidence;origin.empty=empty;
                var selected=new MpvTvInput(origin);BooleanSupplier current=()->true;
                var first=selected.bind(URI,current);
                check(selected.resume(URI,first,current)==first && !first.declaredSeekable(),"misdeclared range");
                check(origin.commands.size()==1 && origin.closes.get()==1,"probe not bounded/closed");
            }
            public static void main(String[] args) throws Exception {
                var origin=new Origin();var selected=new MpvTvInput(origin);BooleanSupplier current=()->true;
                var initial=selected.bind(URI,current);
                check(!initial.declaredSeekable() && origin.commands.isEmpty(),"URI binding did I/O or declared unknown seekable");
                var proven=selected.resume(URI,initial,current);
                check(proven!=initial && proven.declaredSeekable() && proven.declaredSize()==LENGTH,"range not used");
                check(proven.belongsTo(current) && origin.commands.size()==1 && origin.bytes.get()==1 &&
                    origin.closes.get()==1,"one body byte and one owned probe");
                check(origin.commands.get(0).position==1 && origin.commands.get(0).length==1,"probe requested extra data");
                try(proven){
                    proven.open();
                    check(proven.seek(100)==100,"declared position not available");
                    var b=new byte[1];
                    check(proven.read(b,0,1)==1 && b[0]==100,"wrong owned bytes after seek");
                    origin.conflict=true;
                    try {proven.seek(102);throw new AssertionError("changed range accepted");}
                    catch(IOException expected){check(!proven.stillOwned(),"mismatched cursor remained live");}
                }
                rejected(Map.of("Accept-Ranges",List.of("bytes")),false);
                rejected(Map.of("content-range",List.of("bytes 0-0/4096")),false);
                rejected(Map.of("content-range",List.of("bytes 1-1/*")),false);
                rejected(Map.of("content-range",List.of("bytes 1-1/9999999999999999999")),false);
                rejected(Map.of("Content-Range",List.of("bytes 1-1/4096"),"content-range",List.of("bytes 1-1/4097")),false);
                rejected(Map.of("Content-Range",List.of("bytes 1-1/4096")),true);

                var waiting=new Origin();waiting.waitForCancel=true;
                var lifetime=new AtomicBoolean(true);BooleanSupplier old=lifetime::get;
                var retiring=new MpvTvInput(waiting);var retired=retiring.bind(URI,old);
                var inFlight=new FutureTask<>(()->{
                    try{retiring.resume(URI,retired,old);return false;}
                    catch(IOException expected){return true;}
                });
                var thread=new Thread(inFlight);thread.setDaemon(true);thread.start();
                check(waiting.blocked.await(1,TimeUnit.SECONDS),"probe didn't start");
                lifetime.set(false);retiring.cancelProbe();
                check(inFlight.get(1,TimeUnit.SECONDS) && waiting.closes.get()==1,"retired probe did not abort and close");
                var next=new Origin();var successor=new MpvTvInput(next);
                check(successor.resume(URI,successor.bind(URI,current),current).declaredSeekable(),"abort touched successor");
                System.out.println("TV_MPV_RESUME_RANGE 9/9 actual TV input/cursor with controlled sources; Android not run");
            }
        }
    """,
}

with tempfile.TemporaryDirectory(prefix="tv-mpv-resume-") as d:
    temporary=Path(d)
    paths=[]
    for name,content in stubs.items():
        path=temporary/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content,encoding="utf-8")
        paths.append(path)
    original=here.parents[1]/"app/src/leanback/java/com/fingmi593/tv/MpvProgressiveInput.java"
    paths.extend((original,here/"MpvTvInput.java",here/"MpvReadWindow.java"))
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                    "-Xlint:all,-options","-Werror","-encoding","UTF-8","-d",temporary,*paths],check=True,timeout=20)
    subprocess.run(["java","-cp",temporary,"com.fingmi593.tv.MpvTvResumeInputCheck"],check=True,timeout=8)
