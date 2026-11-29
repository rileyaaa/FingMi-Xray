package com.github.catvod.utils;

import java.util.HashMap;
import java.util.Map;

/** Test-only in-memory preference boundary; never packaged in an AAR. */
public final class Prefers {
    private static final Map<String,Object> values=new HashMap<>();
    public static boolean getBoolean(String k){return (Boolean)values.getOrDefault(k,false);}
    public static int getInt(String k){return getInt(k,0);}
    public static int getInt(String k,int fallback){return (Integer)values.getOrDefault(k,fallback);}
    public static String getString(String k){return (String)values.getOrDefault(k,"");}
    public static void put(String k,boolean v){values.put(k,v);}
    public static void put(String k,int v){values.put(k,v);}
    public static void put(String k,String v){values.put(k,v);}
}
