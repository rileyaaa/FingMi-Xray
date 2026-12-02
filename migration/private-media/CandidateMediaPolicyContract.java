package com.fongmi.android.tv.player.media;

import java.util.Base64;
import java.util.Set;

public final class CandidateMediaPolicyContract {
    private static int checks;
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("Candidate media policy contract " + checks);
        checks++;
    }
    public static void main(String[] args) {
        // Synthetic fixture bytes, not a key for any media.
        String kid = Base64.getUrlEncoder().withoutPadding().encodeToString(new byte[16]);
        byte[] b = new byte[16]; b[0] = 1;
        String key = Base64.getUrlEncoder().withoutPadding().encodeToString(b);
        String item = "{\"kty\":\"oct\",\"kid\":\"" + kid + "\",\"k\":\"" + key + "\"}";
        String jwk = "{\"keys\":[" + item + "],\"type\":\"temporary\"}";
        check(CandidateMediaPolicy.localJwk(jwk) != null);
        check(CandidateMediaPolicy.localJwk("{\"keys\":[" + item + "]}") != null);
        for (String invalid : new String[] {"", "https://example.invalid", "{}", "{\"keys\":[]}",
                "{\"keys\":[" + item + "," + item + "]}", jwk + "{}", jwk.replace("temporary","persistent-license"),
                jwk.replace("\"oct\"","\"RSA\""), jwk.replace(key, key + "="), jwk.replace(key,"abc"),
                jwk.replace("\"keys\":", "\"keys\":[],\"keys\":"),
                jwk.replace("\"kty\":", "\"kty\":\"oct\",\"kty\":"),
                jwk.replace("\"k\":", "\"unexpected\":1,\"k\":")}) {
            check(CandidateMediaPolicy.localJwk(invalid) == null);
        }
        check(!CandidateMediaPolicy.explicitCmg("https", "application/vnd.apple.mpegurl", Set.of(), null));
        check(!CandidateMediaPolicy.explicitCmg("https", null, Set.of("quality"), "edition=0"));
        check(CandidateMediaPolicy.explicitCmg("cmg+hls", null, Set.of(), null));
        check(CandidateMediaPolicy.explicitCmg("https", "application/x-cmg", Set.of(), null));
        check(CandidateMediaPolicy.explicitCmg("https", null, Set.of("CMG"), null));
        check(CandidateMediaPolicy.explicitCmg("https", null, Set.of(), "cmg=1"));
        check(!CandidateMediaPolicy.explicitDiscMenu("file", "video/iso", Set.of(), "edition=1"));
        check(!CandidateMediaPolicy.explicitDiscMenu("https", "video/mp2t", Set.of(), null));
        check(CandidateMediaPolicy.explicitDiscMenu("bdj", null, Set.of(), null));
        check(CandidateMediaPolicy.explicitDiscMenu("file", "video/iso", Set.of("menu"), null));
        System.out.println("PASS_CANDIDATE_MEDIA_POLICY_CONTRACT " + checks);
    }
}
