#!/usr/bin/env python3
"""Verify a real fetched TV tree and construct an uncommitted import tree.

No remote operations, checkout modifications, ref updates or source execution.
The caller obtains the fixed TV commit with normal Git in the same object store
and supplies a detached, clean worktree of that commit for native identity.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

TV = 'd3a0b84b24cf6628d72a4dbc2be453875b005536'
TREE = '82953e314d3009f039bb220db05ca537e0eadc92'
NODE = {
    'arm64-v8a': (48803656, '7d67394af0372548427e861114347e6823aa1024', 'ELF64', 'AArch64'),
    'armeabi-v7a': (42630016, 'b3ee38e42c29663d4eca7d7fef290a2959603fa2', 'ELF32', 'ARM'),
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def git(repo, *args, data=None, env=None):
    return subprocess.run(['git', '-C', str(repo), *args], input=data,
                          stdout=subprocess.PIPE, check=True, env=env).stdout


def entries(repo, ref, recursive=True):
    args = ['ls-tree', '-z'] + (['-r'] if recursive else []) + [ref]
    out = {}
    for line in git(repo, *args).split(b'\0'):
        if not line:
            continue
        meta, path = line.split(b'\t', 1)
        mode, kind, oid = meta.split(b' ')
        require(path not in out, 'duplicate tree path')
        out[path] = (mode, kind, oid)
    return out


def candidate_tree(repo, base, upstream):
    original = entries(repo, base)
    wanted = dict(original)
    additions = {}
    for path, entry in upstream.items():
        mode, kind, oid = entry
        require(kind == b'blob' and mode in (b'100644', b'100755', b'120000'),
                'unsupported upstream object: ' + repr(path))
        dest = b'docs/UPSTREAM_README.md' if path == b'README.md' else path
        require(dest not in wanted or wanted[dest] == entry,
                'unexpected import collision: ' + repr(dest))
        wanted[dest] = entry
        if dest not in original:
            additions[dest] = entry
    with tempfile.TemporaryDirectory(prefix='fingmi-import-index-') as work:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(work) / 'index'))
        git(repo, 'read-tree', base, env=env)
        data = b''.join(mode + b' ' + oid + b'\t' + path + b'\0'
                        for path, (mode, _, oid) in sorted(additions.items()))
        if data:
            git(repo, 'update-index', '-z', '--index-info', data=data, env=env)
        tree = git(repo, 'write-tree', env=env).decode().strip()
        require(entries(repo, tree) == wanted, 'candidate tree identity mismatch')
    return tree, len(original), len(wanted), len(additions)


def inspect_node(repo, tv_checkout, upstream):
    for abi, (size, oid, elf_class, machine) in NODE.items():
        name = 'nodejs/src/main/jniLibs/' + abi + '/libnode.so'
        p = tv_checkout / name
        require(upstream.get(name.encode()) == (b'100644', b'blob', oid.encode()),
                'Node blob identity: ' + abi)
        require(p.is_file() and not p.is_symlink() and p.stat().st_size == size,
                'Node physical size: ' + abi)
        require(git(repo, 'hash-object', '--no-filters', str(p)).decode().strip() == oid,
                'Node physical blob: ' + abi)
        with p.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        header = subprocess.check_output(['readelf', '-hW', str(p)], text=True)
        require(re.search(r'^\s*Class:\s+' + elf_class + r'\s*$', header, re.M), 'Node ELF class: ' + abi)
        require(re.search(r'^\s*Machine:\s+' + machine + r'\s*$', header, re.M), 'Node ELF machine: ' + abi)
        require(re.search(r'^\s*Type:\s+DYN\b', header, re.M), 'Node ELF type: ' + abi)
        dynamic = subprocess.check_output(['readelf', '-dW', str(p)], text=True)
        needed = re.findall(r'Shared library: \[([^\]]+)\]', dynamic)
        loads = [l.split() for l in subprocess.check_output(['readelf', '-lW', str(p)], text=True).splitlines()
                 if l.lstrip().startswith('LOAD ')]
        require(loads, 'Node has no PT_LOAD: ' + abi)
        alignment = [int(l[-1], 16) for l in loads]
        congruent = all(int(l[1], 16) % 16384 == int(l[2], 16) % 16384 for l in loads)
        symbols = subprocess.check_output(['readelf', '--dyn-syms', '-W', str(p)], text=True)
        start = any(len(row) >= 8 and row[3] == 'FUNC' and row[4] in ('GLOBAL', 'WEAK')
                    and row[5] in ('DEFAULT', 'PROTECTED') and row[6] != 'UND'
                    and row[7].split('@')[0] == '_ZN4node5StartEiPPc'
                    for row in (l.split() for l in symbols.splitlines()))
        print('NODE_PHYSICAL', abi, size, oid, digest, flush=True)
        print('NODE_ELF', abi, elf_class, machine, 'LOAD_ALIGN', alignment,
              'CONGRUENT_16K', congruent, 'NODE_START', start, 'NEEDED', ','.join(needed), flush=True)
        # Report exact ABI facts before the gate; this is not license/runtime proof.
        require(start, 'Node required Start export missing: ' + abi)
        require(min(alignment) >= 16384 and congruent, 'Node project 16KiB gate: ' + abi)


def main():
    require(len(sys.argv) == 3, 'usage: verify-tv-import.py <clean-repo> <fixed-tv-worktree>')
    repo, tv_checkout = map(lambda s: Path(s).resolve(), sys.argv[1:])
    lock = json.loads((repo / 'UPSTREAM.lock.json').read_text(encoding='utf-8'))
    require(lock['state'] == 'BOOTSTRAP_ONLY_UPSTREAM_NOT_IMPORTED', 'not an import bootstrap')
    require(lock['upstream']['commit'] == TV and lock['upstream']['tree'] == TREE, 'lock identity')
    require(git(tv_checkout, 'rev-parse', 'HEAD').decode().strip() == TV, 'TV worktree commit')
    require(git(repo, 'rev-parse', TV + '^{tree}').decode().strip() == TREE, 'TV object tree')
    require(git(repo, 'rev-parse', '--path-format=absolute', '--git-common-dir') ==
            git(tv_checkout, 'rev-parse', '--path-format=absolute', '--git-common-dir'), 'different object stores')
    require(not git(tv_checkout, 'status', '--porcelain=v1', '-uno'), 'TV worktree changed')
    root = {p: e for p, e in entries(repo, TV, False).items() if p != b'.github'}
    expected = {r['path'].encode(): (r['mode'].encode(), r['type'].encode(), r['sha'].encode())
                for r in lock['upstream']['root_entries']}
    require(root == expected, 'upstream root entries differ')
    upstream = {p: e for p, e in entries(repo, TV).items() if not p.startswith(b'.github/')}
    require(len(upstream) == 1363 == lock['upstream']['expected_blob_paths'], 'upstream leaf count')
    print('PASS_TV_SOURCE_TREE', TV, TREE, len(upstream), flush=True)
    inspect_node(repo, tv_checkout, upstream)
    base = git(repo, 'rev-parse', 'HEAD').decode().strip()
    tree, before, after, added = candidate_tree(repo, base, upstream)
    print('PASS_TV_IMPORT_CANDIDATE_TREE', tree, 'BASE', base, 'BASE_FILES', before,
          'CANDIDATE_FILES', after, 'ADDED', added, flush=True)
    print('NODE_PRODUCER_LICENSE_MATCH_PENDING; NO_COMMIT_NO_PUSH_NO_ANDROID_BUILD', flush=True)


if __name__ == '__main__':
    main()
