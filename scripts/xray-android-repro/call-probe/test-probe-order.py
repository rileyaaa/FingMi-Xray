from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
ROOT=Path(__file__).resolve().parent
STUBS={
'android/app/Activity.java':'package android.app; public class Activity { public static final int RESULT_OK=-1, RESULT_CANCELED=0; }',
'android/os/Bundle.java':'''package android.os; public class Bundle extends java.util.HashMap<String,String> {public String getString(String k){return get(k);} public void putString(String k,String v){put(k,v);}}''',
'android/content/pm/PackageInfo.java':'''package android.content.pm; public class PackageInfo {public int versionCode=593; public String versionName="5.9.3";}''',
'android/content/pm/PackageManager.java':'''package android.content.pm; public class PackageManager {public PackageInfo getPackageInfo(String n,int f){var p=new PackageInfo();if(Boolean.getBoolean("wrongVersion"))p.versionCode=563;return p;}}''',
'android/content/Context.java':'''package android.content; public class Context {public String getPackageName(){return "com.fongmi.android.tv";} public android.content.pm.PackageManager getPackageManager(){return new android.content.pm.PackageManager();} public ClassLoader getClassLoader(){return getClass().getClassLoader();}}''',
'android/app/Instrumentation.java':'''package android.app; import android.os.Bundle; public class Instrumentation {public java.util.List<String> trace=new java.util.ArrayList<>(); public int result;public String answer;public void onCreate(Bundle b){} public void start(){onStart();}public void onStart(){} public android.content.Context getTargetContext(){return new android.content.Context();}public void sendStatus(int n,Bundle b){if(n!=1)throw new AssertionError();trace.add(b.getString("phase"));} public void finish(int n,Bundle b){result=n;answer=b.getString("result");}}''',
'go/Seq.java':'''package go; public class Seq {static {if(Boolean.getBoolean("seqFail"))throw new UnsatisfiedLinkError("private withheld");}}''',
'com/fingmi593/bridge/Bridge.java':'''package com.fingmi593.bridge; public class Bridge {static {if(Boolean.getBoolean("loadFail"))throw new UnsatisfiedLinkError("private withheld");}public static int checks,trusts; public static String version(){return Boolean.getBoolean("badVersionResult")?"":"known but withheld";}public static void checkOptions(String s,String p,boolean u,boolean f){checks++;if(!s.equals("trojan://fake+password@example.invalid:443")||!p.isEmpty()||u||f)throw new AssertionError();if(Boolean.getBoolean("checkFail"))throw new IllegalArgumentException("private withheld");} public static boolean needsCertificateTrust(String s,String p){trusts++;return Boolean.getBoolean("wrongTrust");}}''',
'org/fingmi593/bridgecallproof/Cases.java':'''package org.fingmi593.bridgecallproof; public class Cases {public static void main(String[] a){var probe=new BridgeCallProbe();var bundle=new android.os.Bundle();bundle.putString("mode",a[0]);probe.onCreate(bundle);if(!String.join(",",probe.trace).equals(a[1])||!probe.answer.equals(a[2])||probe.result!=Integer.parseInt(a[3]))throw new AssertionError(probe.trace+" "+probe.answer+" "+probe.result);System.out.println("PASS "+a[0]+" "+probe.answer+" "+probe.trace);}}'''}
RESOLVED='RESOLVE_ENTER,RESOLVE_RETURN'
SEQ=RESOLVED+',SEQ_ENTER,SEQ_RETURN'
OK=SEQ+',INIT_ENTER,INIT_RETURN'
CASES=[
([],['INIT',OK,'VERIFIED','-1']),
([],['VERSION',OK+',VERSION_ENTER,VERSION_RETURN','VERIFIED','-1']),
([],['CHECK',OK+',CHECK_ENTER,CHECK_RETURN','VERIFIED','-1']),
([],['TRUST',OK+',TRUST_ENTER,TRUST_RETURN_NOT_REQUIRED','VERIFIED','-1']),
(['-DseqFail=true'],['CHECK',RESOLVED+',SEQ_ENTER','LINKAGE_ERROR','0']),
(['-DloadFail=true'],['CHECK',SEQ+',INIT_ENTER','LINKAGE_ERROR','0']),
(['-DcheckFail=true'],['CHECK',OK+',CHECK_ENTER','TARGET_EXCEPTION','0']),
(['-DwrongTrust=true'],['TRUST',OK+',TRUST_ENTER','REFUSED','0']),
(['-DbadVersionResult=true'],['VERSION',OK+',VERSION_ENTER','REFUSED','0']),
(['-DwrongVersion=true'],['CHECK','','REFUSED','0']),
([],['START','','REFUSED','0'])]
with TemporaryDirectory() as temp:
    dst=Path(temp)
    for name,source in STUBS.items():
        file=dst/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_text(source)
    subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-encoding','UTF-8','-d',temp,*map(str,dst.rglob('*.java')),str(ROOT/'BridgeCallProbe.java')],check=True,timeout=30)
    for flags,args in CASES:
        subprocess.run(['java',*flags,'-cp',temp,'org.fingmi593.bridgecallproof.Cases',*args],check=True,timeout=8)
print('BRIDGE_CALL_ORDER 11/11 actual probe, Android stubs, no actual native execution')
