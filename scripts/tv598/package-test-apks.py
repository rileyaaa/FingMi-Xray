#!/usr/bin/env python3
"""Verify both actual ABI outputs and sign an explicitly separate TV test application."""
from pathlib import Path
import argparse,base64,hashlib,json,re,struct,subprocess,zipfile

PACKAGE="com.fongmi.android.tv.tv598test"
ABIS={"arm64-v8a":183,"armeabi-v7a":40}
def run(*args):
    return subprocess.check_output([str(x) for x in args],stderr=subprocess.STDOUT,text=True)
def certificate_fingerprints(output):
    # Official apksigner --print-certs-pem avoids unstable human-readable digest labels.
    # https://developer.android.com/tools/apksigner
    blocks=re.findall(r'-----BEGIN CERTIFICATE-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END CERTIFICATE-----',output)
    assert 1<=len(blocks)<=8,"Missing or excessive verified signer certificates"
    return {hashlib.sha256(base64.b64decode(re.sub(r'\s+','',body),validate=True)).hexdigest() for body in blocks}
def main():
    parser=argparse.ArgumentParser();parser.add_argument("project",type=Path);parser.add_argument("sdk",type=Path);parser.add_argument("output",type=Path)
    a=parser.parse_args();a.output.mkdir(exist_ok=False)
    tools=a.sdk/"build-tools/37.0.0"
    for tool in ("apksigner","zipalign","aapt2"):assert (tools/tool).is_file(),tool
    provenance=json.loads((a.project/"TV598_MATERIALIZATION.json").read_text())
    source=provenance["source_commit"]
    assert re.fullmatch("[a-f0-9]{40}",source)
    candidates=list((a.project/"app/build/outputs/apk/leanback/debug").glob("*.apk"))
    assert len(candidates)==2,"Expected exactly the real two-ABI APK pair"
    key=a.output.parent/"tv598-ephemeral-test-key.jks"
    assert not key.exists()
    # This is an ephemeral test signer for a separate application ID, never a production credential.
    run("keytool","-genkeypair","-keystore",key,"-storepass","android","-keypass","android","-alias","tv598-test","-keyalg","RSA","-keysize","3072","-validity","365","-dname","CN=FingMi TV 598 Ephemeral Test,OU=Non-production")
    expected_signer=certificate_fingerprints(run("keytool","-exportcert","-rfc","-keystore",key,"-storepass","android","-alias","tv598-test"))
    records=[];certificates=set();seen=set()
    try:
        for apk in candidates:
            meta=run(tools/"aapt2","dump","badging",apk)
            assert "package: name='"+PACKAGE+"'" in meta and "versionCode='598'" in meta
            assert "versionName='5.9.8-tv-test'" in meta
            manifest=run(tools/"aapt2","dump","xmltree",apk,"--file","AndroidManifest.xml")
            assert not re.search(r"BOOT_COMPLETED|QUICKBOOT_POWERON|\.service\.UpdateService|BIND_VPN_SERVICE",manifest)
            assert "android.permission.REQUEST_INSTALL_PACKAGES" in manifest
            services=[x for x in re.split(r"(?m)^\s*E: ",manifest) if x.startswith("service ") and "com.fingmi593.tv.TvXrayService" in x]
            assert len(services)==1 and re.search(r":exported\(0x[0-9a-f]+\)=false\b",services[0])
            with zipfile.ZipFile(apk) as z:
                assert z.testzip() is None
                libs=[n for n in z.namelist() if n.startswith("lib/") and n.endswith(".so")]
                abis={n.split('/')[1] for n in libs};assert len(abis)==1
                abi=abis.pop();assert abi in ABIS and abi not in seen;seen.add(abi)
                assert all(n.count('/')==2 for n in libs)
                for name in libs:
                    with z.open(name) as f:header=f.read(20)
                    assert header[:4]==b'\x7fELF' and header[5]==1 and struct.unpack('<H',header[18:20])[0]==ABIS[abi],name
                with zipfile.ZipFile(a.project/"app/open/bridge.aar") as bridge:
                    bridge_names=[n for n in bridge.namelist() if n.startswith('jni/'+abi+'/') and n.endswith('.so')]
                    assert len(bridge_names)==1,"Ambiguous current bridge"
                    current_bridge=bridge_names[0]
                    assert z.read('lib/'+current_bridge[4:])==bridge.read(current_bridge),"APK bridge differs from current verified source input"
                assert 'classes.dex' in z.namelist()
            aligned=a.output.parent/(abi+'-aligned.apk')
            run(tools/"zipalign","-P","16","-f","4",apk,aligned)
            signed=a.output/("FingMi-Xray-598-test-"+abi+".apk")
            run(tools/"apksigner","sign","--ks",key,"--ks-key-alias","tv598-test","--ks-pass","pass:android","--key-pass","pass:android","--out",signed,aligned)
            signed_meta=run(tools/"apksigner","verify","--verbose","--print-certs-pem",signed)
            (a.project/"TV598_SIGNER_VERIFY.json").write_text(json.dumps({"abi":abi,"output":signed_meta[:32768]},indent=2)+'\n')
            actual_signer=certificate_fingerprints(signed_meta)
            assert actual_signer==expected_signer and len(actual_signer)==1,"Unexpected verified APK signer"
            cert=next(iter(actual_signer));certificates.add(cert)
            run(tools/"zipalign","-c","-P","16","4",signed)
            records.append({"abi":abi,"file":signed.name,"size":signed.stat().st_size,"sha256":hashlib.file_digest(signed.open('rb'),'sha256').hexdigest(),"native_libraries":len(libs),"signer_sha256":cert})
            print("TV598_TEST_APK_VERIFIED",abi,records[-1]["sha256"],"not Android runtime acceptance",flush=True)
        assert seen==set(ABIS) and len(certificates)==1
        receipt={"schema":1,"source_commit":source,"package":PACKAGE,"versionCode":598,"versionName":"5.9.8-tv-test","signing":"ephemeral non-production signer; both ABIs share one certificate","state":"DUAL_ABI_PACKAGED_SIGNED_NOT_RUNTIME_ACCEPTED","apks":records}
        (a.output/"APK_MANIFEST.json").write_text(json.dumps(receipt,indent=2)+'\n')
        (a.output/"INSTALL.txt").write_text("Separate TV test application: "+PACKAGE+"\nChoose your TV's ABI. This does not overwrite the original TV or Mobile installation.\nBoth APKs in this run use one ephemeral test signing identity. A later run may require removing ONLY this test app first.\nDo not remove the original app or its data. Android/Hisense acceptance is not established by packaging alone.\nSource commit: "+source+"\n")
    finally:
        key.unlink(missing_ok=True)
if __name__=="__main__":main()
