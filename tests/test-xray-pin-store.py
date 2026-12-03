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
 static String prefix()throws Exception{
  return "hy2_pin_"+HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(ID.getBytes(StandardCharsets.UTF_8)));
 }
 static void encrypt(Map<String,Object> out,String value)throws Exception{
  Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
  cipher.init(Cipher.ENCRYPT_MODE,key);
  out.put(prefix()+"_ct",Base64.getEncoder().encodeToString(cipher.doFinal(value.getBytes(StandardCharsets.US_ASCII))));
  out.put(prefix()+"_iv",Base64.getEncoder().encodeToString(cipher.getIV()));
 }
 public static void main(String[] args)throws Exception{
  Provider provider=new Provider("PinStoreFixture","1","JVM fixture only") {};
  provider.put("KeyStore.AndroidKeyStore",Store.class.getName());Security.addProvider(provider);
  Context context=new Context();
  var prefs=context.getSharedPreferences(XrayCertificatePins.PREFS,0);
  var legacy=context.getSharedPreferences(XrayCertificatePins.LEGACY_PREFS,0);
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
  XrayCertificatePins.resetAll(context);
  ok(migrated.get(ID).isEmpty()&&key==null,"explicit reset restores absence");
  System.out.println("PASS_XRAY_PIN_STORE_FAIL_CLOSED "+checks+" JVM_AES_GCM_STORAGE_KEYSTORE_DOUBLES");
 }
}""",
}

def run(source):
    with tempfile.TemporaryDirectory(prefix="xray-pin-store-") as tmp:
        root = Path(tmp)
        for name, data in {**FIXTURES, "com/fingmi/xray/security/XrayCertificatePins.java": source}.items():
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

if __name__ == "__main__":
    main()
