"""Real certificate-pin store source with JVM AES-GCM and synthetic Android storage/keystore."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "xray/src/main/java/com/fingmi/xray/security/XrayCertificatePins.java"
FIXTURES = {
    "android/content/SharedPreferences.java": """package android.content;
import java.util.Map;
public interface SharedPreferences {
 Map<String,?> getAll(); boolean contains(String k);
 String getString(String k,String d); Editor edit();
 interface Editor { Editor putString(String k,String v); Editor remove(String k); boolean commit(); }
}""",
    "android/content/Context.java": """package android.content;
import java.util.*;
public class Context {
 public static final int MODE_PRIVATE=0;
 private final Map<String,Memory> stores=new HashMap<>();
 public Memory getSharedPreferences(String name,int mode){return stores.computeIfAbsent(name,k->new Memory());}
 public static class Memory implements SharedPreferences {
  public final Map<String,Object> values=new HashMap<>();
  public boolean failRead,failCommit;
  public Map<String,?> getAll(){if(failRead)throw new IllegalStateException("fixture read failure");return new HashMap<>(values);}
  public boolean contains(String k){return values.containsKey(k);}
  public String getString(String k,String d){return (String)values.getOrDefault(k,d);}
  public Editor edit(){return new Editor(){
   final Map<String,String> writes=new HashMap<>();final Set<String> removes=new HashSet<>();
   public Editor putString(String k,String v){writes.put(k,v);return this;}
   public Editor remove(String k){removes.add(k);return this;}
   public boolean commit(){if(failCommit)return false;removes.forEach(values::remove);values.putAll(writes);return true;}
  };}
 }
}""",
    "android/security/keystore/KeyProperties.java": """package android.security.keystore;
public final class KeyProperties {
 public static final String KEY_ALGORITHM_AES="AES",BLOCK_MODE_GCM="GCM",ENCRYPTION_PADDING_NONE="NoPadding";
 public static final int PURPOSE_ENCRYPT=1,PURPOSE_DECRYPT=2;
}""",
    "android/security/keystore/KeyGenParameterSpec.java": """package android.security.keystore;
public final class KeyGenParameterSpec implements java.security.spec.AlgorithmParameterSpec {
 public static final class Builder {
  public Builder(String alias,int purposes){}
  public Builder setBlockModes(String... modes){return this;}
  public Builder setEncryptionPaddings(String... values){return this;}
  public Builder setRandomizedEncryptionRequired(boolean value){return this;}
  public KeyGenParameterSpec build(){return new KeyGenParameterSpec();}
 }
}""",
    "android/util/Base64.java": """package android.util;
public final class Base64 {
 public static final int NO_WRAP=2;
 public static byte[] decode(String s,int flags){return java.util.Base64.getDecoder().decode(s);}
 public static String encodeToString(byte[] b,int flags){return java.util.Base64.getEncoder().encodeToString(b);}
}""",
    "com/fingmi/xray/security/PinStoreContract.java": """package com.fingmi.xray.security;
import android.content.Context;
import java.io.*;
import java.security.*;
import java.security.cert.Certificate;
import java.util.*;
import javax.crypto.*;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;

public final class PinStoreContract {
 static SecretKey key=new SecretKeySpec(new byte[16],"AES");
 static final String ID="owned-fixture", PIN="a".repeat(64);
 static int checks;
 public static final class Store extends KeyStoreSpi {
  public KeyStore.Entry engineGetEntry(String a,KeyStore.ProtectionParameter p){return key==null?null:new KeyStore.SecretKeyEntry(key);}
  public Key engineGetKey(String a,char[] p){return key;}
  public Certificate[] engineGetCertificateChain(String a){return null;}
  public Certificate engineGetCertificate(String a){return null;}
  public Date engineGetCreationDate(String a){return new Date(0);}
  public void engineSetKeyEntry(String a,Key k,char[] p,Certificate[] c){throw new UnsupportedOperationException();}
  public void engineSetKeyEntry(String a,byte[] k,Certificate[] c){throw new UnsupportedOperationException();}
  public void engineSetCertificateEntry(String a,Certificate c){throw new UnsupportedOperationException();}
  public void engineDeleteEntry(String a){key=null;}
  public Enumeration<String> engineAliases(){return Collections.enumeration(key==null?List.of():List.of(XrayCertificatePins.KEY_ALIAS));}
  public boolean engineContainsAlias(String a){return key!=null&&a.equals(XrayCertificatePins.KEY_ALIAS);}
  public int engineSize(){return key==null?0:1;}
  public boolean engineIsKeyEntry(String a){return engineContainsAlias(a);}
  public boolean engineIsCertificateEntry(String a){return false;}
  public String engineGetCertificateAlias(Certificate c){return null;}
  public void engineStore(OutputStream s,char[] p){}
  public void engineLoad(InputStream s,char[] p){}
 }
 static void ok(boolean v,String why){checks++;if(!v)throw new AssertionError(why);}
 interface Call {void run()throws Exception;}
 static void reject(Call c,String why)throws Exception{
  try{c.run();}catch(IllegalStateException e){ok(e.getMessage().contains("explicitly reset Xray security"),why+" reset diagnostic");return;}
  throw new AssertionError(why+" accepted");
 }
 static String prefix()throws Exception{return prefix(ID);}
 static String prefix(String identity)throws Exception{
  return "hy2_pin_"+HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(identity.getBytes(StandardCharsets.UTF_8)));
 }
 static void encrypt(Map<String,Object> out,String value)throws Exception{encrypt(out,ID,value);}
 static void encrypt(Map<String,Object> out,String identity,String value)throws Exception{
  Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
  cipher.init(Cipher.ENCRYPT_MODE,key);
  out.put(prefix(identity)+"_ct",Base64.getEncoder().encodeToString(cipher.doFinal(value.getBytes(StandardCharsets.US_ASCII))));
  out.put(prefix(identity)+"_iv",Base64.getEncoder().encodeToString(cipher.getIV()));
 }
 public static void main(String[] args)throws Exception{
  Provider provider=new Provider("PinStoreFixture","1","JVM fixture only") {};
  provider.put("KeyStore.AndroidKeyStore",Store.class.getName());Security.addProvider(provider);
  Context context=new Context();
  var prefs=context.getSharedPreferences(XrayCertificatePins.PREFS,0);
  var legacy=context.getSharedPreferences(XrayCertificatePins.LEGACY_PREFS,0);
  var record=new com.fingmi.xray.config.XrayPreferences(context);
  var recordFile=context.getSharedPreferences(com.fingmi.xray.config.XrayPreferences.PREFS,0);
  String link="trojan://synthetic@example.invalid:443";
  var absent=com.fingmi.xray.config.XrayPreferences.State.ABSENT;
  var damagedState=com.fingmi.xray.config.XrayPreferences.State.DAMAGED;
  ok(record.snapshot().state()==absent&&!record.snapshot().isLiveAutoBuiltinEnabled(),"new install default off");
  record.save(link,false,false,"UserGroup","TVBS,My*",false);
  recordFile.edit().remove("live_auto_builtin").commit();recordFile.restart();
  ok(record.snapshot().shareLink().equals(link)&&!record.snapshot().isLiveAutoBuiltinEnabled(),"old record default off");
  record.save(link,false,false,"UserGroup","TVBS,My*",true);recordFile.restart();
  ok(record.snapshot().isLiveAutoBuiltinEnabled()&&record.snapshot().channels().equals("TVBS,My*"),"persistent union");
  recordFile.failNext=true;
  try{record.save(link,false,false,"","",false);throw new AssertionError("write failure accepted");}catch(IllegalStateException expected){}
  recordFile.restart();
  ok(record.snapshot().isLiveAutoBuiltinEnabled()&&record.snapshot().channels().equals("TVBS,My*"),"toggle and custom rollback");
  record.save(link,false,false);recordFile.restart();
  ok(record.snapshot().isLiveAutoBuiltinEnabled()&&record.snapshot().groups().equals("UserGroup"),"legacy option preservation");
  recordFile.edit().putString("live_auto_builtin","bad").commit();
  ok(record.snapshot().state()==damagedState,"bad flag accepted");
  record.save(link,false,false,"","",false);
  record.clear();recordFile.restart();
  ok(record.snapshot().state()==absent&&!recordFile.contains("live_auto_builtin"),"clear left rules");
  recordFile.edit().putBoolean("live_auto_builtin",true).commit();
  ok(record.snapshot().state()==damagedState,"orphan builtin converted to opt-out");
  recordFile.edit().remove("live_auto_builtin").commit();
  var pins=new XrayCertificatePins(context);
  String ct=prefix()+"_ct",iv=prefix()+"_iv";
  ok(pins.get(ID).isEmpty(),"true absence");
  prefs.values.put(ct,"x");reject(()->pins.get(ID),"missing IV");
  prefs.values.clear();prefs.values.put(iv,"x");reject(()->pins.get(ID),"missing ciphertext");
  prefs.values.put(ct,"");reject(()->pins.get(ID),"empty ciphertext");
  prefs.values.put(ct,"x");prefs.values.put(iv,"");reject(()->pins.get(ID),"empty IV");
  prefs.values.put(ct,null);reject(()->pins.get(ID),"null ciphertext");
  prefs.values.put(ct,123);reject(()->pins.get(ID),"wrong type");
  prefs.values.clear();encrypt(prefs.values,PIN);
  ok(pins.get(ID).equals(PIN),"actual AES-GCM decrypted fingerprint");
  var saved=new HashMap<>(prefs.values);
  prefs.values.put(ct,"%%%");reject(()->pins.get(ID),"invalid base64");
  prefs.values.clear();prefs.values.putAll(saved);
  byte[] bad=Base64.getDecoder().decode((String)prefs.values.get(ct));bad[0]^=1;
  prefs.values.put(ct,Base64.getEncoder().encodeToString(bad));reject(()->pins.get(ID),"GCM authentication failure");
  prefs.values.clear();encrypt(prefs.values,"");reject(()->pins.get(ID),"empty plaintext");
  encrypt(prefs.values,"z".repeat(64));reject(()->pins.get(ID),"invalid fingerprint");
  prefs.values.clear();prefs.values.putAll(saved);SecretKey original=key;key=null;
  reject(()->pins.get(ID),"missing key");ok(key==null,"missing key regenerated");key=original;
  prefs.failRead=true;reject(()->pins.get(ID),"storage read failure");prefs.failRead=false;
  prefs.values.clear();legacy.values.put(ct,123);
  final var damaged=new XrayCertificatePins(context);reject(()->damaged.get(ID),"unmigrated legacy damage");
  legacy.values.clear();legacy.values.putAll(saved);
  final var migrated=new XrayCertificatePins(context);
  ok(migrated.get(ID).equals(PIN)&&legacy.values.isEmpty(),"actual legacy migration");
  String canonical="hysteria2\\nfixture.invalid\\n443\\nfixture.invalid", alias="hy2"+canonical.substring("hysteria2".length());
  String cc=prefix(canonical)+"_ct",ci=prefix(canonical)+"_iv",ac=prefix(alias)+"_ct",ai=prefix(alias)+"_iv";
  prefs.values.clear();encrypt(prefs.values,alias,PIN.toUpperCase(Locale.ROOT));
  Map<String,Object> oldAlias=new HashMap<>(prefs.values);
  prefs.failCommit=true;reject(()->pins.get(canonical),"alias migration commit failure");
  ok(prefs.values.equals(oldAlias),"migration must preserve original pair on failure");
  prefs.failCommit=false;
  ok(pins.get(canonical).equals(PIN.toUpperCase(Locale.ROOT)),"legacy hy2 pin migrated");
  ok(prefs.values.containsKey(cc)&&prefs.values.containsKey(ci)&&!prefs.values.containsKey(ac)&&!prefs.values.containsKey(ai),"atomic alias key retirement");
  ok(pins.get(alias).equals(PIN.toUpperCase(Locale.ROOT)),"both spellings share trust");
  Map<String,Object> canonicalOnly=new HashMap<>(prefs.values);
  encrypt(prefs.values,alias,PIN);
  ok(pins.get(alias).equals(PIN.toUpperCase(Locale.ROOT))&&prefs.values.equals(canonicalOnly),"equivalent digest aliases merged without overwrite");
  encrypt(prefs.values,alias,"b".repeat(64));Map<String,Object> conflict=new HashMap<>(prefs.values);
  reject(()->pins.get(alias),"conflicting alias pins");ok(prefs.values.equals(conflict),"conflict preserves both pairs");
  prefs.values.clear();prefs.values.putAll(canonicalOnly);prefs.values.put(ac,"damaged");
  reject(()->pins.get(canonical),"partial alias beside valid canonical");
  prefs.values.clear();prefs.values.putAll(canonicalOnly);
  reject(()->pins.put(alias,"b".repeat(64)),"existing canonical protected from alias overwrite");
  ok(prefs.values.equals(canonicalOnly),"conflicting write leaves pin unchanged");
  prefs.values.clear();legacy.values.putAll(oldAlias);
  final var oldStore=new XrayCertificatePins(context);
  ok(oldStore.get(canonical).equals(PIN.toUpperCase(Locale.ROOT))&&legacy.values.isEmpty(),"legacy store then alias migration");
  Context.owner=context;
  Context.provider=new XraySecureProvider();
  String reset=new com.fingmi.xray.config.XraySecureState(context).beginDelete();
  XraySecureClient.completeDelete(new Context(true),reset);
  ok(migrated.get(ID).isEmpty()&&key==null,"explicit reset restores absence");
  System.out.println("PASS_XRAY_PIN_STORE_FAIL_CLOSED "+checks+" JVM_AES_GCM_STORAGE_KEYSTORE_DOUBLES");
 }
}""",
}

FIXTURES.update({'android/content/ContentResolver.java': 'package android.content; public class ContentResolver {public android.os.Bundle call(android.net.Uri u,String m,String a,android.os.Bundle b){return Context.provider.call(m,a,b);}}', 'android/content/ContentProvider.java': 'package android.content; public abstract class ContentProvider {public Context getContext(){return Context.owner;} public abstract boolean onCreate(); public abstract android.os.Bundle call(String m,String a,android.os.Bundle b);public abstract android.database.Cursor query(android.net.Uri u,String[] p,String s,String[] a,String o);public abstract String getType(android.net.Uri u);public abstract android.net.Uri insert(android.net.Uri u,ContentValues v);public abstract int delete(android.net.Uri u,String s,String[] a);public abstract int update(android.net.Uri u,ContentValues v,String s,String[] a);}', 'android/content/ContentValues.java': 'package android.content; public class ContentValues {}', 'android/database/Cursor.java': 'package android.database; public interface Cursor {}', 'android/net/Uri.java': 'package android.net; public class Uri {public static Uri parse(String s){return new Uri();}}', 'android/os/Bundle.java': 'package android.os; public class Bundle {final java.util.Map<String,Object> m=new java.util.HashMap<>();public void putString(String k,String v){m.put(k,v);}public String getString(String k){return (String)m.get(k);}public void putBoolean(String k,boolean v){m.put(k,v);}public boolean getBoolean(String k,boolean d){return (Boolean)m.getOrDefault(k,d);}}', 'android/os/Binder.java': 'package android.os; public class Binder {public static int uid=123;public static int getCallingUid(){return uid;}}', 'android/os/Process.java': 'package android.os; public class Process {public static int myUid(){return 123;}}', 'android/os/Looper.java': 'package android.os; public class Looper {private static final Looper l=new Looper();public static Looper getMainLooper(){return l;}public static Looper myLooper(){return l;}}', 'android/os/Handler.java': 'package android.os; import java.util.*;public class Handler {public static List<Runnable> now=new ArrayList<>(),later=new ArrayList<>();public Handler(Looper l){}public boolean post(Runnable r){now.add(r);return true;}public boolean postDelayed(Runnable r,long t){later.add(r);return true;}public void removeCallbacks(Runnable r){now.remove(r);later.remove(r);}public static void drain(){while(!now.isEmpty())now.remove(0).run();}public static void timeout(){for(Runnable r:List.copyOf(later)){later.remove(r);r.run();}}}', 'android/content/Context.java': 'package android.content;\nimport java.util.*;import android.net.Uri;import android.os.Bundle;\npublic class Context {\n public static final int MODE_PRIVATE=0;public final boolean remote;public static Context owner;public static ContentProvider provider;\n private final Map<String,Memory> stores=new HashMap<>();\n public Context(){this(false);}public Context(boolean remote){this.remote=remote;}\n public Context getApplicationContext(){return this;}public String getPackageName(){return "fixture.invalid";}\n public Memory getSharedPreferences(String n,int m){if(remote)throw new AssertionError("remote opened preferences");return stores.computeIfAbsent(n,k->new Memory());}\n public ContentResolver getContentResolver(){return new ContentResolver();}\n public static class Memory implements SharedPreferences {\n  public final Map<String,Object> values=new HashMap<>(), disk=new HashMap<>();public boolean failNext,failAll,failRemoval,mutateOnFailure=true,failRead,failCommit;\n  public Map<String,?> getAll(){if(failRead)throw new IllegalStateException("fixture read failure");return new HashMap<>(values);}public boolean contains(String k){return values.containsKey(k);}\n  public String getString(String k,String d){return (String)values.getOrDefault(k,d);}public boolean getBoolean(String k,boolean d){return (Boolean)values.getOrDefault(k,d);}\n  public void restart(){values.clear();values.putAll(disk);}\n  public Editor edit(){return new Editor(){final Map<String,Object> writes=new HashMap<>();final Set<String> removes=new HashSet<>();\n   public Editor putString(String k,String v){writes.put(k,v);return this;}public Editor putBoolean(String k,boolean v){writes.put(k,v);return this;}public Editor remove(String k){removes.add(k);return this;}\n   public boolean commit(){boolean fail=failAll||failNext||failCommit||(failRemoval&&removes.contains("security_delete_pending"));failNext=false;\n    if(!fail||(!failCommit&&mutateOnFailure)){removes.forEach(values::remove);values.putAll(writes);}if(fail)return false;\n    disk.clear();disk.putAll(values);return true;}\n  };}\n }\n}', 'android/content/SharedPreferences.java': 'package android.content;\nimport java.util.Map;\npublic interface SharedPreferences {\n Map<String,?> getAll(); boolean contains(String k);\n String getString(String k,String d); boolean getBoolean(String k,boolean d); Editor edit();\n interface Editor { Editor putString(String k,String v); Editor putBoolean(String k,boolean v); Editor remove(String k); boolean commit(); }\n}', 'com/fingmi/xray/config/XrayShareLinkNormalizer.java': 'package com.fingmi.xray.config; public class XrayShareLinkNormalizer {public static String normalize(String s){if(s==null||s.isEmpty())throw new IllegalArgumentException();return s;}}'})

# Extend the combined Android fixture with all SharedPreferences value editors
# admitted by the typed rollback, including damaged older records.
combined_pref = 'android/content/SharedPreferences.java'
combined_editor = FIXTURES[combined_pref]
FIXTURES[combined_pref] = combined_editor.replace(
    'Editor remove(String k);',
    'Editor remove(String k);'
    'default Editor putInt(String k,int v){throw new AssertionError();}'
    'default Editor putLong(String k,long v){throw new AssertionError();}'
    'default Editor putFloat(String k,float v){throw new AssertionError();}'
    'default Editor putStringSet(String k,java.util.Set<String> v){throw new AssertionError();}')
COMBINED_SOURCES = ['xray/src/main/java/com/fingmi/xray/config/XrayPreferences.java', 'xray/src/main/java/com/fingmi/xray/config/XraySecureState.java', 'xray/src/main/java/com/fingmi/xray/security/XraySecureClient.java', 'xray/src/main/java/com/fingmi/xray/security/XraySecureProvider.java', 'xray/src/main/java/com/fingmi/xray/config/XrayLiveAutoRules.java', 'xray/src/main/java/com/fingmi/xray/config/XrayBuiltinLiveCatalog.java']

def run(source):
    with tempfile.TemporaryDirectory(prefix="xray-pin-store-") as tmp:
        root = Path(tmp)
        combined = {rel.split('/java/',1)[1]: (ROOT / rel).read_text(encoding='utf-8') for rel in COMBINED_SOURCES}
        for name, data in {**FIXTURES, **combined, "com/fingmi/xray/security/XrayCertificatePins.java": source}.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(data, encoding="utf-8")
        # Keep the same instance final for the storage-negative lambdas.
        java = Path(os.environ["JAVA_HOME"]) / "bin"
        subprocess.run([str(java / "javac"), "--release", "17", "-d", tmp,
                        *map(str, sorted(root.rglob("*.java")))], check=True, timeout=45)
        return subprocess.run([str(java / "java"), "-cp", tmp, "com.fingmi.xray.security.PinStoreContract"],
                              capture_output=True, text=True, timeout=25)

def main():
    source = SRC.read_text(encoding="utf-8")
    result = run(source)
    assert result.returncode == 0 and "PASS_XRAY_PIN_STORE_FAIL_CLOSED" in result.stdout, result.stdout + result.stderr
    print(result.stdout.strip(), flush=True)
    anchor = 'if (!hasCiphertext && !hasIv) return "";'
    assert source.count(anchor) == 1
    result = run(source.replace(anchor, 'if (!hasCiphertext || !hasIv) return "";'))
    assert result.returncode != 0 and "AssertionError: missing IV accepted" in result.stderr, result.stdout + result.stderr
    print("PASS_XRAY_PIN_STORE_PARTIAL_ABSENCE_NEGATIVE JVM_NO_ANDROID_KEYSTORE", flush=True)
    anchor = 'if (old.isEmpty()) return current;'
    assert source.count(anchor) == 1
    result = run(source.replace(anchor, 'if (true) return current;'))
    assert result.returncode != 0 and "AssertionError: alias migration commit failure accepted" in result.stderr, result.stdout + result.stderr
    print("PASS_XRAY_ALIAS_OMISSION_NEGATIVE JVM_NO_ANDROID_KEYSTORE", flush=True)

if __name__ == "__main__":
    main()
