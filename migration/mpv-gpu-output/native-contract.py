#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay actual projected C command body against explicit native boundary fixtures."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent

def blob(b):return hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest()
def main(source):
    text=source.read_text();start=text.index('struct gpu_output_option {');end=text.index('static void cmd_android_surface_frame(void *p)',start) if 'static void cmd_android_surface_frame(void *p)' in text else len(text)
    body=text[start:end]
    if blob(body.encode())!='1ecbb179df3c3195ff45955d6139abad642fe6c2':raise RuntimeError('native slice drift')
    controls=[('missing_entry_guard','if (entry_bound && (expected_entry <= 0 || !mpctx->playing ||','if (false && (expected_entry <= 0 || !mpctx->playing ||','wrong entry rejected'),('wrong_target_accepted','if (entry_bound && cmd->success &&','if (false && cmd->success &&','mismatched target rollback')]
    with tempfile.TemporaryDirectory(prefix='gpu-native-') as td:
        root=Path(td)
        for case in [None,*controls]:
            candidate=body
            if case:
                name,old,new,expected=case
                if body.count(old)!=1:raise RuntimeError('mutant anchor')
                candidate=body.replace(old,new,1)
            (root/'native-command.inc').write_text(candidate)
            binary=root/'contract'
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-sign-compare','-I',str(root),str(HERE/'native-contract.c'),'-o',str(binary)],check=True,timeout=60)
            p=subprocess.run([str(binary)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=20)
            if not case:
                if p.returncode:raise RuntimeError(p.stdout)
                print(p.stdout.strip())
            else:
                if p.returncode!=1 or 'FAIL_GPU_NATIVE '+expected not in p.stdout:raise RuntimeError(p.stdout)
                print('PASS_GPU_NATIVE_NEGATIVE',name,p.stdout.strip())

if __name__=='__main__':main(Path(sys.argv[1]))
