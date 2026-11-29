#!/usr/bin/env python3
"""Stage the real upstream and reviewed recovery port in the local Git store.

Requires ordinary fetched Git objects. Does not push, sign, package, or publish.
The prior preflight tree is a fixed identity, not a source substitute.
"""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile

BASE = 'caf2563fe957b45364a993939f6466da6394c580'
EXPECTED = 'def641acd8193136b268b141e3e237de5ac09339'
TV = 'd3a0b84b24cf6628d72a4dbc2be453875b005536'
TV_TREE = '82953e314d3009f039bb220db05ca537e0eadc92'


def main():
    if len(sys.argv) != 3:
        raise RuntimeError('usage: stage-candidate.py <clean-repo> <result.json>')
    repo, output = [Path(p).resolve() for p in sys.argv[1:]]
    helper = runpy.run_path(str(repo / 'tests/verify-tv-import.py'))
    git, entries, require, union = [helper[k] for k in
                                   ('git', 'entries', 'require', 'candidate_tree')]
    head = git(repo, 'rev-parse', 'HEAD').decode().strip()
    require(not git(repo, 'status', '--porcelain=v1'), 'dirty clean checkout')
    require(git(repo, 'rev-parse', TV + '^{tree}').decode().strip() == TV_TREE,
            'fixed TV tree absent or different')
    lock = json.loads(git(repo, 'show', head + ':UPSTREAM.lock.json'))
    require(lock['upstream']['commit'] == TV and lock['upstream']['tree'] == TV_TREE,
            'upstream lock drift')
    upstream = {p: e for p, e in entries(repo, TV).items() if not p.startswith(b'.github/')}
    require(len(upstream) == 1363 and all(e[:2] == (b'100644', b'blob')
                                         for e in upstream.values()), 'TV leaf drift')
    old_tree, _, count, _ = union(repo, BASE, upstream)
    require(old_tree == EXPECTED and count == 1423, 'prior preflight identity drift')
    raw, _, raw_count, _ = union(repo, head, upstream)
    print('PASS_PRIOR_CANDIDATE_IDENTITY', old_tree, flush=True)
    plan = json.loads(git(repo, 'show', head + ':migration/recovery-port.json'))
    require(plan['schema'] == 1 and plan['upstream'] == TV
            and plan['preflight_base'] == BASE and plan['preflight_tree'] == EXPECTED,
            'port provenance drift')
    before = entries(repo, raw)
    wanted = dict(before)
    changes = {}
    require(len(plan['rows']) == 14, 'reviewed port count')
    for row in plan['rows']:
        path = row['path'].encode('utf-8')
        require(path not in changes and all(x not in ('', '.', '..', '.git')
                for x in row['path'].split('/')) and not path.startswith(b'/')
                and b'\\' not in path, 'invalid port path')
        old = before.get(path)
        if row['base'] is None:
            require(old is None and 'add' in row and 'edits' not in row, 'addition collision')
            data = row['add'].encode('utf-8')
        else:
            require(old == (b'100644', b'blob', row['base'].encode())
                    and 'edits' in row and 'add' not in row, 'port base drift: ' + row['path'])
            data = git(repo, 'cat-file', 'blob', row['base'])
            for a, b in row['edits']:
                a, b = a.encode('utf-8'), b.encode('utf-8')
                require(a and data.count(a) == 1, 'port anchor drift: ' + row['path'])
                data = data.replace(a, b, 1)
        oid = git(repo, 'hash-object', '--stdin', data=data).decode().strip()
        require(oid == row['result'], 'port output drift: ' + row['path'])
        require(git(repo, 'hash-object', '-w', '--stdin', data=data).decode().strip() == oid,
                'local Git object identity')
        wanted[path] = changes[path] = (b'100644', b'blob', oid.encode())
        print('PORT_SOURCE', row['path'], row['base'], oid, flush=True)
    with tempfile.TemporaryDirectory(prefix='fingmi-port-index-') as work:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(work) / 'index'))
        git(repo, 'read-tree', raw, env=env)
        index = b''.join(mode + b' ' + oid + b'\t' + path + b'\0'
                         for path, (mode, _, oid) in sorted(changes.items()))
        git(repo, 'update-index', '-z', '--index-info', data=index, env=env)
        ported = git(repo, 'write-tree', env=env).decode().strip()
        require(entries(repo, ported) == wanted, 'unscoped port tree change')
    result = dict(base=head, upstream=TV, prior_tree=old_tree, raw_tree=raw,
                  raw_files=raw_count, ported_tree=ported, ported_files=len(wanted),
                  ports=len(changes))
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS_LOCAL_TV_PORTED_TREE', json.dumps(result, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
