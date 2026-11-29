# SPDX-License-Identifier: GPL-3.0-only
"""Physical release artifacts versus Gradle 9.1 component artifact identities.

The fixed Gradle visitor deduplicates by ComponentArtifactIdentifier, not by
filename. DefaultModuleComponentArtifactIdentifier includes the Ivy name/type/
classifier/extension; ModuleComponentFileArtifactIdentifier is a separate
identity class. Both can describe the same physical file. Keep their complete
logical rows, and project exactly equal published bytes only for the older
physical-cache/fixed-coordinate checks.
"""
import copy
import hashlib
import json
from pathlib import Path
import re
import tempfile

DEFAULT_ID = 'org.gradle.internal.component.external.model.DefaultModuleComponentArtifactIdentifier'
FILE_ID = 'org.gradle.internal.component.external.model.ModuleComponentFileArtifactIdentifier'
COMPONENT_FILE_ID = 'org.gradle.internal.component.local.model.ComponentFileArtifactIdentifier'
KINDS = {DEFAULT_ID, FILE_ID, COMPONENT_FILE_ID}
COMPILE = 'releaseUnitTestCompileClasspath'
RUNTIME = 'releaseUnitTestRuntimeClasspath'
AGENT = 'jacocoAgent'
CONFIGS = (COMPILE, RUNTIME, AGENT)
BASE_FIELDS = {'configuration', 'coordinate', 'file', 'variant', 'attributes', 'bytes', 'sha256'}
ID_FIELDS = {'artifact', 'variant_owner', 'capabilities'}


def require(ok, why):
    if not ok:
        raise RuntimeError('host-test artifact identity: ' + why)


def stable(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


def physical_rows(rows, cache, module, selected, report=True):
    """Check all logical rows, return one row per exact physical scope/artifact.

    The actual Gradle report (all identities, variants, edges and bytes) is
    still retained and compared exactly. Never dedup by filename alone, never
    turn a transform, local project result, or unknown ID into a release JAR.
    The existing cache verifier subsequently hashes every physical input and
    enforces the independently pinned Robolectric/agent/other fixed releases.
    """
    cache = cache.resolve()
    logical = set()
    physical = {}
    shared = {}
    aliases = {}
    for row in rows:
        require(isinstance(row, dict) and set(row) == BASE_FIELDS | ID_FIELDS, 'artifact row shape')
        scope, coord = row['configuration'], row['coordinate']
        require(scope in CONFIGS and isinstance(coord, str)
                and re.fullmatch(r'[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+', coord)
                and coord in selected[scope] and row['variant_owner'] == coord,
                'component/variant owner not selected in ' + module + ':' + str(scope))
        require(isinstance(row['variant'], str) and row['variant']
                and isinstance(row['attributes'], dict)
                and all(isinstance(k, str) and isinstance(v, str) for k, v in row['attributes'].items())
                and type(row['bytes']) is int and row['bytes'] > 0
                and isinstance(row['sha256'], str) and re.fullmatch('[0-9a-f]{64}', row['sha256']),
                'invalid variant or byte identity')
        caps = row['capabilities']
        require(isinstance(caps, list) and all(isinstance(c, dict) and set(c) == {'group','name','version'}
                and isinstance(c['group'], str) and isinstance(c['name'], str)
                and (c['version'] is None or isinstance(c['version'], str)) for c in caps),
                'invalid variant capabilities')
        artifact = row['artifact']
        require(isinstance(artifact, dict) and set(artifact) == {'kind','display','filename','ivy'}
                and artifact['kind'] in KINDS and isinstance(artifact['display'], str)
                and isinstance(artifact['filename'], str), 'unrecognized Gradle module artifact ID')
        group, name, version = coord.split(':')
        path = Path(row['file'])
        require(path.is_absolute() and path.is_file() and path.resolve() == path and path.is_relative_to(cache),
                'not a canonical published cache artifact ' + coord)
        parts = path.relative_to(cache).parts
        require(len(parts) == 5 and parts[:2] == (group, name), 'published cache component mismatch ' + coord)
        extension = path.suffix[1:]
        require(extension in ('jar','aar') and row['attributes'].get('artifactType') == extension,
                'raw artifact type mismatch ' + coord)
        require(artifact['filename'] == path.name and artifact['display'] == path.name + ' (' + coord + ')',
                'Gradle artifact ID/file mismatch ' + coord)
        if artifact['kind'] == DEFAULT_ID:
            ivy = artifact['ivy']
            require(isinstance(ivy, dict) and set(ivy) == {'name','type','extension','classifier'}
                    and isinstance(ivy['name'], str) and ivy['name']
                    and isinstance(ivy['type'], str) and ivy['type']
                    and ivy['extension'] == extension
                    and (ivy['classifier'] is None or isinstance(ivy['classifier'], str)),
                    'Ivy artifact identity shape ' + coord)
            expected = ivy['name'] + '-' + version + ('-' + ivy['classifier'] if ivy['classifier'] else '') + '.' + extension
            require(expected == path.name, 'Ivy artifact filename mismatch ' + coord)
        else:
            require(artifact['ivy'] is None, 'unexpected Ivy identity for file artifact ' + coord)
        # A physical cache version alias is only legal for the existing
        # documented Guava cross-version Android/JRE variant rule.
        versions = {version}
        if coord.startswith('com.google.guava:guava:'):
            match = re.fullmatch(r'([0-9]+\.[0-9]+\.[0-9]+)-(jre|android)', version)
            if match:
                flavor = {'standard-jvm':'jre','android':'android'}.get(row['attributes'].get('org.gradle.jvm.environment'))
                require(flavor is not None and path.name == 'guava-' + match[1] + '-' + flavor + '.jar',
                        'Guava selected artifact/variant drift')
                versions.add(match[1] + '-' + flavor)
        require(parts[2] in versions, 'published cache version mismatch ' + coord)
        # Gradle's seenArtifacts set is per view; a repeated exact ID is not
        # a second valid artifact, even if the supplied variant differs.
        lid = (scope, coord, stable(artifact))
        require(lid not in logical, 'duplicate logical artifact ID ' + coord + ':' + scope)
        logical.add(lid)
        key = (coord, path.name)
        payload = (str(path), row['bytes'], row['sha256'])
        require(key not in shared or shared[key] == payload, 'same artifact name has conflicting bytes/path ' + coord)
        shared[key] = payload
        scoped = (scope, *key)
        aliases.setdefault(scoped, []).append(artifact)
        physical.setdefault(scoped, row)
    require({key[0] for key in physical} == set(CONFIGS), 'missing physical configuration ' + module)
    if report:
        for key, ids in sorted(aliases.items()):
            if len(ids) > 1:
                print('HOST_TEST_ARTIFACT_ID_ALIAS', module, stable({'configuration':key[0], 'coordinate':key[1],
                    'filename':key[2], 'identities':ids, 'sha256':physical[key]['sha256']}), flush=True)
        print('PASS_HOST_TEST_LOGICAL_PHYSICAL_IDENTITY', module, len(rows), len(physical), flush=True)
    return [physical[key] for key in sorted(physical)]


def selftest():
    # Focused synthetic cache fixtures: use the Gradle 9.1 source identity
    # forms, and the actual previously observed Guava consumer/variant pair.
    # The prior failed UI manifest did not survive; no fixture is called it.
    with tempfile.TemporaryDirectory(prefix='host-test-identity-') as tmp:
        root = Path(tmp)
        cache = root/'modules-2/files-2.1'
        def row(scope, coord, content, extension='jar', kind=FILE_ID, actual_version=None, attrs=None):
            g, a, v = coord.split(':')
            v2 = actual_version or v
            name = a + '-' + v2 + '.' + extension
            p = cache/g/a/v2/hashlib.sha1(content).hexdigest().lstrip('0')/name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
            artifact = {'kind':kind,'display':name+' ('+coord+')','filename':name,'ivy':None}
            if kind == DEFAULT_ID:
                artifact['ivy'] = {'name':a,'type':extension,'extension':extension,'classifier':None}
            return {'configuration':scope,'coordinate':coord,'file':str(p),'variant':'fixture',
                    'attributes':{'artifactType':extension,**(attrs or {})},'bytes':len(content),
                    'sha256':hashlib.sha256(content).hexdigest(),'artifact':artifact,'variant_owner':coord,
                    'capabilities':[]}
        guava = 'com.google.guava:guava:33.4.8-jre'
        core = 'androidx.core:core:1.7.0'
        agent = 'org.jacoco:org.jacoco.agent:0.8.13'
        rows = [row(COMPILE, core, b'aar', 'aar', DEFAULT_ID),
                row(COMPILE, core, b'aar', 'aar'),
                row(RUNTIME, core, b'aar', 'aar'),
                row(COMPILE, guava, b'guava', actual_version='33.4.8-android', attrs={'org.gradle.jvm.environment':'android'}),
                row(RUNTIME, guava, b'guava', actual_version='33.4.8-android', attrs={'org.gradle.jvm.environment':'android'}),
                row(AGENT, agent, b'agent', kind=DEFAULT_ID)]
        selected = {scope:{r['coordinate'] for r in rows if r['configuration'] == scope} for scope in CONFIGS}
        # The old key rejects the two distinct exact Gradle identities.
        old = [(r['coordinate'],Path(r['file']).name) for r in rows if r['configuration']==COMPILE]
        require(len(old) != len(set(old)), 'old key collision not reproduced')
        require(len(physical_rows(rows, cache, 'lib-ui', selected, False)) == 5, 'exact alias rejected')
        # A second DefaultModule ID with a different Ivy type is also distinct
        # (Gradle DefaultIvyArtifactName.equals includes type; getFileName does not).
        another = copy.deepcopy(rows[0])
        another['artifact']['ivy']['type'] = 'custom-aar'
        require(len(physical_rows(rows+[another], cache, 'lib-ui', selected, False)) == 5, 'Ivy type identity lost')
        conflict = row(COMPILE, core, b'changed', 'aar')
        transformed = root/'9.1.0/transforms/x/transformed/classes.jar'
        transformed.parent.mkdir(parents=True)
        transformed.write_bytes(b'aar')
        project = root/'libraries/ui/buildout/intermediates/classes.jar'
        project.parent.mkdir(parents=True)
        project.write_bytes(b'aar')
        def change(index, **kwargs):
            result = copy.deepcopy(rows)
            result[index].update(kwargs)
            return result
        failures = [rows+[copy.deepcopy(rows[0])], rows+[dict(rows[0],variant='other')],
                    [rows[0],conflict,*rows[2:]], change(1,sha256='0'*64), change(1,bytes=999),
                    change(1,variant_owner='wrong:module:1'), change(1,coordinate='wrong:module:1'),
                    change(1,file=str(transformed)), change(1,file=str(project)),
                    change(1,attributes={'artifactType':'android-classes-jar'}),
                    change(1,artifact=dict(rows[1]['artifact'],kind='unknown')),
                    change(1,artifact=dict(rows[1]['artifact'],filename='wrong.aar')),
                    change(0,artifact=dict(rows[0]['artifact'],ivy=dict(rows[0]['artifact']['ivy'],extension='jar'))),
                    change(3,attributes={'artifactType':'jar','org.gradle.jvm.environment':'standard-jvm'}),
                    rows[:-1]]
        for i,bad in enumerate(failures):
            try:
                physical_rows(bad, cache, 'lib-ui', selected, False)
            except RuntimeError:
                continue
            raise RuntimeError('accepted identity negative case ' + str(i))
        print('PASS_HOST_TEST_ARTIFACT_IDENTITY_SELFTEST', 2, len(failures), flush=True)


if __name__ == '__main__':
    selftest()
