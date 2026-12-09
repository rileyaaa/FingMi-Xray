package com.fingmi593.policy;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.HashSet;

/** Verify the TV form does not lose any existing synthetic native test case before validation. */
public final class DraftFixtureContract {
    public static void main(String[] args) throws Exception {
        var input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        var seen = new HashSet<String>();
        for(String line; (line=input.readLine()) != null;) {
            int sep=line.indexOf('\t');
            if (sep<=0 || !line.substring(0,sep).matches("[a-zA-Z0-9_+.-]{1,100}") || !seen.add(line.substring(0,sep)))
                throw new AssertionError("unrecognised or duplicate test case");
            String id=line.substring(0,sep);
            try {
                String source=new String(Base64.getDecoder().decode(line.substring(sep+1)),StandardCharsets.UTF_8);
                if(!DraftInput.singleShare(source).equals(source)) throw new AssertionError("changed fixture: "+id);
            } catch(RuntimeException invalid) {
                throw new AssertionError("rejected fixture: "+id);
            }
        }
        if(seen.size()!=44) throw new AssertionError("incomplete fixture coverage: "+seen.size());
        System.out.println("PASS_593_DRAFT_NATIVE_MATRIX "+seen.size()+" SYNTHETIC INPUTS ONLY");
    }
}
