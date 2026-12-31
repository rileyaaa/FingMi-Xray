// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import java.security.*;
import java.security.cert.Certificate;
import java.util.*;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import java.lang.reflect.Proxy;

/** Only Android preferences and test key custody are in-memory boundaries. AES/GCM, JSON and store methods are real. */
public final class FixturePreferences {
    final Map<String,Object> disk=new HashMap<>();
    final java.util.ArrayDeque<Boolean> outcomes=new java.util.ArrayDeque<>();
    int writes;
    Runnable afterFailedWrite;
    void outcomes(boolean... values){for(boolean value:values)outcomes.add(value);}
    static volatile SecretKey fixtureKey;
    final SharedPreferences prefs;
    FixturePreferences() throws Exception{
        final Provider provider=new Provider("SettingsTrustFixture","1","Scratch only; no Android framework edit"){};
        provider.put("KeyStore.AndroidKeyStore",Store.class.getName());
        if (Security.addProvider(provider)==-1) throw new AssertionError("duplicate key provider");
        var g=KeyGenerator.getInstance("AES");
        g.init(128);
        fixtureKey=g.generateKey();
        prefs=(SharedPreferences)Proxy.newProxyInstance(getClass().getClassLoader(),
             new Class<?>[]{SharedPreferences.class},(target,m,argv)->switch(m.getName()){
                case "contains" -> disk.containsKey((String)argv[0]);
                case "getString" -> (String)disk.getOrDefault((String)argv[0],(String)argv[1]);
                case "getAll" -> new HashMap<>(disk);
                case "edit" -> edit();
                default -> throw new AssertionError("unexpected pref call "+m.getName());
             });
    }
    private SharedPreferences.Editor edit(){
        var writes=new HashMap<String,Object>();
        Set<String> removes=new HashSet<>();
        return (SharedPreferences.Editor)Proxy.newProxyInstance(getClass().getClassLoader(),
            new Class<?>[]{SharedPreferences.Editor.class},(target,m,argv)->switch(m.getName()){
                case "putString","putBoolean","putInt","putLong","putFloat"->{writes.put((String)argv[0],argv[1]);yield target;}
                case "putStringSet"->{writes.put((String)argv[0],new HashSet<>((Set<?>)argv[1]));yield target;}
                case "remove"->{removes.add((String)argv[0]);yield target;}
                case "commit"->{
                    FixturePreferences.this.writes++;
                    for(String key:removes) disk.remove(key);
                    disk.putAll(writes); // Android may publish in-memory edits before disk persistence.
                    boolean committed=outcomes.isEmpty() || outcomes.remove();
                    if (!committed && afterFailedWrite!=null) {
                        var after=afterFailedWrite; afterFailedWrite=null; after.run();
                    }
                    yield committed;
                }
                default->throw new AssertionError("unexpected editor call "+m.getName());
            });
    }
    Context context(){
        return new ContextWrapper(null){
            @Override public Context getApplicationContext(){return this;}
            @Override public SharedPreferences getSharedPreferences(String name,int mode){
                if(!name.equals("fingmi_tv_593_xray_v1")||mode!=0) throw new AssertionError("wrong prefs namespace");
                return prefs;
            }
        };
    }
    public static final class Store extends KeyStoreSpi {
        private static final String ALIAS="fingmi_tv_593_xray_v1";
        @Override public void engineLoad(java.io.InputStream in,char[] pwd){}
        @Override public KeyStore.Entry engineGetEntry(String alias,KeyStore.ProtectionParameter type){
            if(!ALIAS.equals(alias)||type!=null)throw new AssertionError("wrong key custody");
            return fixtureKey==null?null:new KeyStore.SecretKeyEntry(fixtureKey);
        }
        @Override public Key engineGetKey(String alias,char[] ignored){return engineContainsAlias(alias)?fixtureKey:null;}
        @Override public boolean engineContainsAlias(String alias){return ALIAS.equals(alias)&&fixtureKey!=null;}
        @Override public boolean engineIsKeyEntry(String alias){return engineContainsAlias(alias);}
        @Override public int engineSize(){return fixtureKey==null?0:1;}
        @Override public Enumeration<String> engineAliases(){return Collections.enumeration(fixtureKey==null?List.of():List.of(ALIAS));}
        @Override public Certificate[] engineGetCertificateChain(String alias){return null;}
        @Override public Certificate engineGetCertificate(String alias){return null;}
        @Override public Date engineGetCreationDate(String alias){return null;}
        @Override public boolean engineIsCertificateEntry(String alias){return false;}
        @Override public String engineGetCertificateAlias(Certificate c){return null;}
        @Override public void engineStore(java.io.OutputStream out,char[] pwd){throw new AssertionError("no key file produced");}
        @Override public void engineDeleteEntry(String alias){if(engineContainsAlias(alias))fixtureKey=null;}
        @Override public void engineSetKeyEntry(String a,Key b,char[] c,Certificate[] d){throw new UnsupportedOperationException();}
        @Override public void engineSetKeyEntry(String a,byte[] b,Certificate[] c){throw new UnsupportedOperationException();}
        @Override public void engineSetCertificateEntry(String a,Certificate b){throw new UnsupportedOperationException();}
    }
}
