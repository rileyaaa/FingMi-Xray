#!/usr/bin/env python3
"""Actual Java bridge/security regression; native, JSON, pins and normalization are boundaries.

Only pre-normalized synthetic links. No sockets, Core/JNI, QUIC, AndroidKeyStore,
JSON parser conformance or device playback is tested. Native calls are recorded
and restricted to the two probe methods with loopback-only fixture addresses.
"""
from pathlib import Path
import hashlib
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    'config/XrayConfigFactory.java': '02fc97efe66cf13e5808b6fd70ad5b9827fee604',
    'core/LibXrayBridge.java': 'd7505c975e95ac92370f71a636055412ac29a24b',
    'security/XrayShareLinkSecurity.java': '85b05ad4551c5db60769ff1e9f908ab9baf2d49a',
}
# JSON value containers only: token transport intentionally replaces parsing.
# This lets the real bridge's method/payload/error handling run without bringing
# a different JSON dependency into the product or claiming a native wire test.
FIXTURE = {
'org/json/JSONException.java': '''package org.json;
public class JSONException extends RuntimeException {
    public JSONException(String value) { super(value); }
}''',
'org/json/JSONObject.java': '''package org.json;
import java.util.*;
public class JSONObject {
    private static final Map<String,JSONObject> objects=new HashMap<>();
    private final Map<String,Object> values=new LinkedHashMap<>();
    public JSONObject() {}
    public JSONObject(String id) {
        JSONObject other=objects.get(id);
        if(other==null) throw new JSONException("invalid fixture token, not a JSON parser");
        for(var e:other.values.entrySet())values.put(e.getKey(),copy(e.getValue()));
    }
    static Object copy(Object value){if(value instanceof JSONObject o)return new JSONObject(o.toString());
        if(value instanceof JSONArray a)return a.copy();return value;}
    public JSONObject put(String key,Object value){values.put(key,value);return this;}
    public Object opt(String key){return values.get(key);}
    public String optString(String key){return optString(key,"");}
    public String optString(String key,String fallback){Object v=opt(key);return v==null?fallback:v.toString();}
    public boolean optBoolean(String key){return Boolean.TRUE.equals(opt(key));}
    public long optLong(String key,long fallback){Object v=opt(key);return v instanceof Number?((Number)v).longValue():fallback;}
    public JSONObject optJSONObject(String key){return opt(key) instanceof JSONObject?(JSONObject)opt(key):null;}
    public Object remove(String key){return values.remove(key);}
    public JSONArray optJSONArray(String key){return opt(key) instanceof JSONArray?(JSONArray)opt(key):null;}
    public String toString(){String id="fixture:"+objects.size();objects.put(id,this);return id;}
}''',
'org/json/JSONArray.java': '''package org.json;
import java.util.*;
public class JSONArray {
    private final List<Object> values=new ArrayList<>();
    public JSONArray() {}
    public JSONArray(String raw){throw new JSONException("JSON string parsing outside this fixture");}
    public JSONArray put(Object v){values.add(v);return this;}
    JSONArray copy(){JSONArray clone=new JSONArray();for(Object v:values)clone.put(JSONObject.copy(v));return clone;}
    public int length(){return values.size();}
    public String optString(int i){return i>=0&&i<values.size()?String.valueOf(values.get(i)):"";}
    public JSONObject optJSONObject(int i){Object v=i>=0&&i<values.size()?values.get(i):null;return v instanceof JSONObject?(JSONObject)v:null;}
    public JSONObject getJSONObject(int i){JSONObject v=optJSONObject(i);if(v==null)throw new JSONException("object absent");return v;}
    public Object get(int i){return values.get(i);}
    public int getInt(int i){return ((Number)values.get(i)).intValue();}
}''',
'com/fingmi/xray/config/XrayShareLinkNormalizer.java': '''package com.fingmi.xray.config;
public final class XrayShareLinkNormalizer {
    public static String normalize(String value){return value;}
}''',
'com/fingmi/xray/security/XrayCertificatePins.java': '''package com.fingmi.xray.security;
import java.util.*;
public final class XrayCertificatePins {
    public final Map<String,String> values=new HashMap<>();
    public int writes; public boolean fail;
    public String get(String identity){return values.getOrDefault(identity,"");}
    public void put(String identity,String pin){if(fail)throw new IllegalStateException("fixture persistence failure");writes++;values.put(identity,pin);}
}''',
'libXray/LibXray.java': '''package libXray;
import java.util.*;import org.json.*;
public final class LibXray {
    public static final List<JSONObject> calls=new ArrayList<>();
    public static String pin="A".repeat(64);public static boolean fail,linkage,badShape;
    public static String invoke(String input) {
        if(linkage)throw new UnsatisfiedLinkError("fixture missing JNI");
        JSONObject r=new JSONObject(input);String method=r.optString("method");
        if(method.equals("convertShareLinksToXrayJson")){
          calls.add(r);
          var candidate=new JSONObject().put("protocol","trojan").put("settings",new JSONObject());
          return new JSONObject().put("success",!fail).put("error",fail?"fixture converter rejected":"")
            .put("data",new JSONObject().put("outbounds",new JSONArray().put(candidate))).toString();
        }
        if(method.equals("testXray")||method.equals("pingBatch")){
          calls.add(r);
          return new JSONObject().put("success",true).put("data",new JSONObject().put("results",
            new JSONArray().put(new JSONObject().put("success",true).put("delay",15)))).toString();
        }
        if(!method.equals("probeTLSCertificate")&&!method.equals("probeHysteria2Certificate"))throw new AssertionError("unexpected native method "+method);
        JSONObject p=(JSONObject)r.opt("payload");String host=p.optString("server");
        if(!host.equals("127.0.0.1")&&!host.equals("::1"))throw new AssertionError("non-fixture target");
        calls.add(r);
        return new JSONObject().put("success",!fail).put("error",fail?"fixture probe rejected":"")
            .put("data",badShape?"wrong shape":new JSONObject().put("sha256",pin)).toString();
    }
    public static void reset(){calls.clear();pin="A".repeat(64);fail=linkage=badShape=false;}
}''',
'ProbeTrustTest.java': r'''import com.fingmi.xray.core.LibXrayBridge;
import com.fingmi.xray.security.*;
import libXray.LibXray;
import org.json.*;
public class ProbeTrustTest {
    static final String A="a".repeat(64),B="b".repeat(64);
    static final String TLS="trojan://fixture@127.0.0.1:443?allowInsecure=1&sni=fixture.invalid&fp=chrome&alpn=h2,http%2F1.1#fixture";
    static final String HY="hysteria2://fixture@127.0.0.1:443?insecure=1&ports=8443-8445,9443&sni=fixture.invalid#fixture";
    static int checks;
    interface Call {void run() throws Exception;}
    static void ok(boolean v,String name){checks++;if(!v)throw new AssertionError(name);}
    static void reject(Call c,String message) throws Exception {
        try{c.run();}catch(Exception e){ok(e.getMessage()!=null&&e.getMessage().contains(message),"wrong rejection: "+e);return;}
        throw new AssertionError("accepted "+message);
    }
    static JSONObject payload(String method){
        ok(LibXray.calls.size()==1,"one probe");JSONObject r=LibXray.calls.get(0);
        ok(r.optLong("apiVersion",0)==2,"API2");ok(r.optString("method").equals(method),"probe method");
        JSONObject p=(JSONObject)r.opt("payload");ok(p.optLong("timeout",0)==10000,"timeout");return p;
    }
    static void trust(String link,String identity,String method,int port) throws Exception {
        LibXray.reset();XrayCertificatePins pins=new XrayCertificatePins();
        XrayShareLinkSecurity security=new XrayShareLinkSecurity(new LibXrayBridge(),pins);
        XrayShareLinkSecurity.PreparedLink first=security.prepare(link);
        JSONObject p=payload(method);
        ok(p.optString("server").equals("127.0.0.1")&&p.optLong("port",0)==port,"host/port");
        ok(p.optString("serverName").equals("fixture.invalid"),"SNI");
        if(method.equals("probeTLSCertificate")){
            ok(p.optString("fingerprint").equals("chrome"),"TLS fingerprint option");
            JSONArray a=p.optJSONArray("alpn");ok(a!=null&&a.length()==2&&a.optString(0).equals("h2")&&a.optString(1).equals("http/1.1"),"ALPN");
        }else ok(p.opt("alpn")==null&&p.opt("fingerprint")==null,"HY2 payload separation");
        ok(first.value().contains("pcs="+A)&&first.value().endsWith("#fixture"),"injected pin and fragment");
        ok(!first.value().toLowerCase().contains("insecure"),"insecure flags removed");
        ok(pins.writes==0&&pins.values.isEmpty(),"prepare must not commit trust");
        first.commitTrust();ok(pins.writes==1&&pins.get(identity).equals(A),"commit identity");
        first.commitTrust();ok(pins.writes==1,"idempotent commit");
        LibXray.reset();new XrayShareLinkSecurity(new LibXrayBridge(),pins).prepare(link).commitTrust();
        ok(pins.writes==1,"saved pin accepted without rewrite");
        LibXray.pin=B;reject(()->security.prepare(link),"certificate changed");
        ok(pins.writes==1&&pins.get(identity).equals(A),"changed certificate overwrote saved pin");
        pins.values.put(identity,"broken");reject(()->security.prepare(link),"fingerprint is invalid");
        String upper=A.toUpperCase(java.util.Locale.ROOT);
        pins.values.put(identity,upper);LibXray.pin=A;
        XrayShareLinkSecurity.PreparedLink legacy;
        try { legacy=security.prepare(link); }
        catch (IllegalStateException e) { throw new AssertionError("legacy uppercase pin rejected",e); }
        ok(legacy.value().contains("pcs="+A),"legacy uppercase pin accepted and normalized");
        legacy.commitTrust();ok(pins.writes==1&&pins.get(identity).equals(upper),"legacy pin need not be rewritten");
        LibXray.pin=B;reject(()->security.prepare(link),"certificate changed");
        ok(pins.get(identity).equals(upper),"different digest cannot replace uppercase legacy pin");
        pins.values.clear();LibXray.pin=A;var pendingA=security.prepare(link);
        LibXray.pin=B;var pendingB=security.prepare(link);
        pendingA.commitTrust();reject(pendingB::commitTrust,"certificate changed");
        ok(pins.get(identity).equals(A),"competing first-trust overwritten");
        pins.values.clear();LibXray.pin=A;var cancelled=security.prepare(link);
        ok(pins.values.isEmpty(),"uncommitted/cancelled operation persisted");
        pins.fail=true;reject(cancelled::commitTrust,"persistence failure");ok(pins.values.isEmpty(),"failed persistence accepted");
        pins.fail=false;cancelled.commitTrust();ok(pins.get(identity).equals(A),"retry explicit commit");
    }
    public static void main(String[] args) throws Exception {
        LibXray.reset();
        XrayCertificatePins schemaPins=new XrayCertificatePins();
        var schemaBridge=new LibXrayBridge();
        var factory=new com.fingmi.xray.config.XrayConfigFactory(schemaBridge,new XrayShareLinkSecurity(schemaBridge,schemaPins));
        factory.checkForSave(TLS,false,false);
        ok(LibXray.calls.size()==2&&schemaPins.writes==0,"schema performed extra native call or wrote pins");
        var converted=(JSONObject)LibXray.calls.get(0).opt("payload");
        String convertedLink=converted.optString("text");
        ok(!convertedLink.contains("allowInsecure")&&convertedLink.contains("pcs="+"0".repeat(64)),"schema-only TLS pin shape");
        ok(LibXray.calls.get(1).optString("method").equals("testXray"),"schema missed testXray");
        var checkedConfig=new JSONObject(((JSONObject)LibXray.calls.get(1).opt("payload")).optString("xrayJson"));
        var outbound=checkedConfig.optJSONArray("outbounds").getJSONObject(0);
        ok(outbound.optString("targetStrategy").equals("ForceIP"),"schema did not check playback strategy");
        ok(schemaBridge.testLatency(checkedConfig,com.fingmi.xray.config.XrayConfigFactory.PROXY_TAG)==15L,"fixture probe");
        var ping=(JSONObject)LibXray.calls.get(2).opt("payload");
        var pingConfig=new JSONObject(ping.optJSONArray("configs").getJSONObject(0).optString("xrayJson"));
        ok(pingConfig.optJSONArray("outbounds").getJSONObject(0).optString("targetStrategy").equals("AsIs"),"probe policy drift");
        ok(outbound.optString("targetStrategy").equals("ForceIP"),"probe mutated playback config");
        LibXray.reset();LibXray.fail=true;
        reject(()->factory.checkForSave(TLS,false,false),"fixture converter rejected");
        ok(LibXray.calls.size()==1&&schemaPins.writes==0,"schema continued after converter rejection");
        String hy=XrayShareLinkSecurity.forSchemaValidation(HY);
        ok(!hy.contains("insecure")&&hy.contains("pcs="+"0".repeat(64)),"schema-only HY2 pin shape");

        trust(TLS,"tcp-tls\ntrojan\n127.0.0.1\n443\nfixture.invalid","probeTLSCertificate",443);
        trust(HY,"hysteria2\n127.0.0.1\n8443\nfixture.invalid","probeHysteria2Certificate",8443);
        trust(HY.replace("hysteria2:","hy2:"),"hysteria2\n127.0.0.1\n8443\nfixture.invalid","probeHysteria2Certificate",8443);
        for(String scheme:new String[]{"trojan","hysteria2"}){
            LibXray.reset();XrayCertificatePins pins=new XrayCertificatePins();var s=new XrayShareLinkSecurity(new LibXrayBridge(),pins);
            String normal=scheme+"://fixture@127.0.0.1:443?sni=fixture.invalid";
            ok(s.prepare(normal).value().equals(normal),"normal TLS changed");ok(LibXray.calls.isEmpty(),"normal TLS preprobe");
            for(String option:new String[]{"pcs="+A,"vcn=fixture.invalid"}){
                var p=s.prepare(normal+"&insecure=1&"+option);p.commitTrust();
                ok(p.value().contains(option)&&!p.value().contains("insecure"),"explicit pin/name changed");
                ok(LibXray.calls.isEmpty()&&pins.writes==0,"explicit pin unexpectedly TOFU");
            }
            String insecure=normal+"&insecure=1";
            for(String bad:new String[]{"","a".repeat(63),"g".repeat(64),"a".repeat(65)}){
                LibXray.pin=bad;reject(()->s.prepare(insecure),"invalid fingerprint");ok(pins.writes==0,"invalid probe persisted");
            }
            LibXray.pin=A;LibXray.fail=true;reject(()->s.prepare(insecure),"fixture probe rejected");
            LibXray.fail=false;LibXray.badShape=true;reject(()->s.prepare(insecure),"invalid response");
            LibXray.badShape=false;LibXray.linkage=true;reject(()->s.prepare(insecure),"native bridge unavailable");
            ok(pins.writes==0,"failed native response trusted");
        }
        LibXray.reset();var bridge=new LibXrayBridge();
        for(String bad:new String[]{"", "z".repeat(64)}){
            LibXray.pin=bad;
            reject(()->bridge.probeTlsCertificate("127.0.0.1",443,"", "",new JSONArray(),10000),"invalid fingerprint");
            reject(()->bridge.probeHysteria2Certificate("127.0.0.1",443,"",10000),"invalid fingerprint");
        }
        LibXray.reset();var s=new XrayShareLinkSecurity(bridge,new XrayCertificatePins());
        s.prepare("hy2://fixture@[::1]:443?insecure=1");JSONObject p=payload("probeHysteria2Certificate");
        ok(p.optString("server").equals("::1")&&p.optString("serverName").isEmpty(),"IPv6 literal SNI");
        for(String ports:new String[]{"0","65536","bad"})reject(()->s.prepare("hy2://fixture@127.0.0.1?insecure=1&ports="+ports),"port hopping is invalid");
        System.out.println("PASS_PROBE_TRUST_ACTUAL_JAVA "+checks+" NO_NATIVE_JSON_KEYSTORE_OR_NETWORK");
    }
}'''
}


def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def main():
    originals = {}
    for name, sha in SOURCES.items():
        path = ROOT / 'xray/src/main/java/com/fingmi/xray' / name
        data = path.read_bytes()
        if path.is_symlink() or blob(data) != sha:
            raise RuntimeError('actual security source identity drift: '+name)
        originals[Path(name).name] = data.decode('utf-8')
    mutations = (
        ('premature TOFU commit', 'XrayShareLinkSecurity.java',
         '        String normalizedObserved = observed.toLowerCase(Locale.ROOT);',
         '        String normalizedObserved = observed.toLowerCase(Locale.ROOT);\n        pins.put(identity, normalizedObserved);'),
        ('accept changed certificate', 'XrayShareLinkSecurity.java',
         '        if (!MessageDigest.isEqual(', '        if (false && !MessageDigest.isEqual('),
        ('case-sensitive pin comparison', 'XrayShareLinkSecurity.java',
         'decodeFingerprint(stored),\n                decodeFingerprint(observed)', 'stored.getBytes(StandardCharsets.US_ASCII),\n                observed.getBytes(StandardCharsets.US_ASCII)'),
        ('overwrite competing trust', 'XrayShareLinkSecurity.java',
         '            verifyStoredPin(stored, fingerprint, kind);', '            pins.put(identity, fingerprint);'),
        ('separate alias identity', 'XrayShareLinkSecurity.java',
         '"hysteria2\\n"', 'uri.getScheme()+"\\n"'),
        ('wrong HY2 native method', 'LibXrayBridge.java',
         '                "probeHysteria2Certificate",', '                "probeTLSCertificate",'),
        ('wrong TLS timeout', 'XrayShareLinkSecurity.java',
         'private static final int PROBE_TIMEOUT_MS = 10_000;', 'private static final int PROBE_TIMEOUT_MS = 1;'),
        ('unvalidated bridge fingerprint', 'LibXrayBridge.java',
         'if (!sha256.matches("(?i)[0-9a-f]{64}"))', 'if (false)'),
    )
    with tempfile.TemporaryDirectory(prefix='fingmi-probe-trust-') as folder:
        root = Path(folder)
        for name, text in FIXTURE.items():
            path = root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        def run(sources):
            for name, text in sources.items():
                location = root / name
                location.parent.mkdir(parents=True, exist_ok=True)
                location.write_text(text, encoding='utf-8')
            out = root/'classes'
            out.mkdir(exist_ok=True)
            subprocess.run(['javac','--release','17','-d',str(out),
                            *map(str, sorted(root.rglob('*.java')))],check=True,text=True,timeout=45)
            return subprocess.run(['java','-ea','-cp',str(out),'ProbeTrustTest'],capture_output=True,text=True,timeout=20)
        result=run(originals)
        if result.returncode or not result.stdout.startswith('PASS_PROBE_TRUST_ACTUAL_JAVA '):
            raise AssertionError(result.stdout+result.stderr)
        print(result.stdout.strip(),flush=True)
        for label,name,before,after in mutations:
            expected=2 if label=='unvalidated bridge fingerprint' else 1
            if originals[name].count(before)!=expected:raise AssertionError('mutation anchor '+label)
            changed=dict(originals);changed[name]=changed[name].replace(before,after)
            result=run(changed)
            if result.returncode==0 or 'AssertionError' not in result.stderr:raise AssertionError('mutation not rejected: '+label+' '+result.stderr)
            print('PASS_PROBE_TRUST_MUTANT_REJECTED '+label,flush=True)
    print('PASS_PROBE_TRUST_NEGATIVES 8 NO_CORE_OR_ANDROID',flush=True)


if __name__=='__main__':
    main()
