#!/usr/bin/env python3
"""Exact scoped class provenance for the two libass-state AARs.

Report both actual archives before any delta rejection. The only extra class
identity under consideration is the Java 8 compiler's per-owner $1 marker.
All changed existing Matroska classes require an independent byte-for-byte
javac replay of the original and exact projected source. No prefix exemption.
"""
import difflib
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import struct
from zipfile import ZipFile, ZIP_STORED

PACKAGE = 'androidx/media3/exoplayer/libass/'
EXTRACTOR = 'androidx/media3/extractor/mkv/MatroskaExtractor'
EXO_MARKER = PACKAGE + 'LibassMediaState$1.class'
MKV_MARKER = EXTRACTOR + '$1.class'
MAX_REPORT = 512

def require(ok, why):
    if not ok:
        raise RuntimeError('libass class evidence: ' + why)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def emit(label, value):
    print(label, json.dumps(value, ensure_ascii=True, sort_keys=True), flush=True)

def class_bytes(jar):
    with ZipFile(BytesIO(jar)) as z:
        return {n: z.read(n) for n in z.namelist() if n.endswith('.class')}

def family(names, owners):
    return {n for n in names if any(n == owner + '.class' or
            n.startswith(owner + '$') and n.endswith('.class') for owner in owners)}

def report(label, before, after, expected_added, expected_changed):
    old, new = before[1][0], after[1][0]
    added, missing = set(new) - set(old), set(old) - set(new)
    changed = {n for n in set(old) & set(new) if old[n] != new[n]}
    emit('LIBASS_STATE_CLASS_INVENTORY', {
        'module': label, 'old_count': len(old), 'new_count': len(new),
        'added': sorted(added), 'missing': sorted(missing), 'changed': sorted(changed),
        'unexpected_added': sorted(added - expected_added),
        'expected_additions_absent': sorted(expected_added - added),
        'unexpected_changed_against_initial_contract': sorted(changed - expected_changed),
        'old_classes_colliding_with_expected_new': sorted(set(old) & expected_added),
        'old_jar_sha256': digest(before[0]), 'new_jar_sha256': digest(after[0])})
    for layer, left, right in (('class', old, new), ('jar_nonclass', before[1][1], after[1][1]),
                               ('aar_payload', before[1][2], after[1][2])):
        names = sorted(n for n in set(left) | set(right) if left.get(n) != right.get(n))
        require(len(names) <= MAX_REPORT, 'unbounded ' + label + ' ' + layer + ' delta')
        for name in names:
            emit('LIBASS_STATE_MEMBER_DELTA', {'module': label, 'layer': layer,
                 'name': name, 'before_sha256': left.get(name), 'after_sha256': right.get(name)})
    return added, missing, changed

def require_witness(actual, replay, required, marker, label):
    # Names come from an exact independent source compile, not the candidate
    # inventory. Even the one possible synthetic class must be in that replay.
    require(required <= set(replay) <= required | {marker},
            label + ' unexpected independently compiled class closure ' + str(sorted(set(replay) - required)))
    require(set(actual) == set(replay),
            label + ' compiler/AAR family identity mismatch; unexpected=' +
            str(sorted(set(actual) - set(replay))) + ' missing=' + str(sorted(set(replay) - set(actual))))
    differences = [n for n in replay if actual[n] != replay[n]]
    for name in sorted(differences):
        emit('LIBASS_STATE_SOURCE_REPLAY_BYTE_MISMATCH', {
            'label': label, 'class': name,
            'actual_sha256': digest(actual[name]), 'replay_sha256': digest(replay[name]),
            'actual_bytes': len(actual[name]), 'replay_bytes': len(replay[name])})
    require(not differences, label + ' exact javac source replay bytes differ')

def marker_identity(raw, name):
    # Inspect the actual classfile rather than allowing any file called $1.
    # javac's Java 8 private-constructor access marker is empty/synthetic.
    require(len(raw) >= 24 and raw[:4] == b'\xca\xfe\xba\xbe', 'marker classfile magic')
    minor, major, count = struct.unpack_from('>HHH', raw, 4)
    require(minor == 0 and major == 52 and 1 < count <= 128, 'marker Java 8 version/pool')
    pos, index, cp = 10, 1, {}
    def take(n):
        nonlocal pos
        require(pos + n <= len(raw), 'truncated marker classfile')
        value = raw[pos:pos+n]
        pos += n
        return value
    def u2():
        return int.from_bytes(take(2), 'big')
    while index < count:
        tag = take(1)[0]
        if tag == 1:
            cp[index] = (tag, take(u2()))
        elif tag == 7:
            cp[index] = (tag, u2())
        elif tag in (8, 16, 19, 20):
            take(2)
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            take(4)
        elif tag in (5, 6):
            take(8)
            index += 1
        elif tag == 15:
            take(3)
        else:
            raise RuntimeError('libass class evidence: unknown marker pool tag')
        index += 1
    flags, self_index, super_index = u2(), u2(), u2()
    def cname(i):
        value = cp.get(i)
        require(value and value[0] == 7, 'marker Class constant')
        text = cp.get(value[1])
        require(text and text[0] == 1, 'marker UTF8 constant')
        return text[1]
    require(flags & 0x1000 and not flags & ~0x1030
            and cname(self_index) == name.removesuffix('.class').encode('ascii')
            and cname(super_index) == b'java/lang/Object'
            and u2() == 0 and u2() == 0 and u2() == 0,
            'marker not the empty compiler-generated class')
    # Read all class attributes; identity of their contents is separately
    # enforced by the independent javac byte match.
    for _ in range(u2()):
        u2()
        take(int.from_bytes(take(4), 'big'))
    require(pos == len(raw), 'marker trailing data')
    emit('LIBASS_STATE_VERIFIED_SYNTHETIC_MARKER',
         {'class': name, 'flags': hex(flags), 'major': major,
          'bytes': len(raw), 'sha256': digest(raw)})

def intermediate_family(root, aar, inventory, owners, label):
    build = aar.parent.parent.parent
    require(aar.parent.name == 'aar' and aar.parent.parent.name == 'outputs'
            and build.is_relative_to(root), 'AGP module output layout')
    directory = build / 'intermediates/javac/release/compileReleaseJavaWithJavac/classes'
    require(directory.is_dir() and directory.resolve() == directory, 'actual Javac output absent')
    actual = {n: inventory[n] for n in family(inventory, owners)}
    observed = {}
    for owner in owners:
        p = directory / (owner + '.class')
        for q in sorted(p.parent.glob(p.stem + '*.class')):
            name = q.relative_to(directory).as_posix()
            if name not in family({name}, {owner}):
                continue
            require(q.is_file() and q.resolve() == q, 'invalid actual Javac member path')
            observed[name] = digest(q.read_bytes())
    require(actual == observed, label + ' actual Javac intermediate / AAR class mismatch')
    emit('LIBASS_STATE_AGP_JAVAC_OWNERSHIP', {
        'label': label, 'directory': str(directory.relative_to(root)), 'classes': observed})

def capture_script(root, work):
    # Read actual JavaCompile configuration *after* the existing assemble
    # tasks. No task compiler options or production Gradle files are modified.
    out = work / 'libass-state-compiler-inputs.json'
    script = work / 'libass-state-compiler-inputs.gradle'
    script.write_text("""
import groovy.json.JsonOutput
import org.gradle.api.tasks.compile.JavaCompile
gradle.projectsEvaluated {
    def root = gradle.rootProject
    if (root.projectDir.canonicalPath != %s) return
    root.tasks.register('fingmiLibassCompilerInputs') {
        dependsOn(':lib-extractor:assembleRelease', ':lib-exoplayer:assembleRelease')
        doLast {
            def result = [:]
            ['lib-extractor', 'lib-exoplayer'].each { name ->
                def t = root.project(':' + name).tasks.named('compileReleaseJavaWithJavac', JavaCompile).get()
                def o = t.options
                result[name] = [
                    compiler: t.javaCompiler.get().metadata.installationPath.asFile.canonicalPath,
                    source: t.sourceCompatibility, target: t.targetCompatibility,
                    release: o.release.orNull, encoding: o.encoding,
                    debug: o.debug, debugLevel: o.debugOptions.debugLevel,
                    classpath: t.classpath.files.collect { it.absolutePath },
                    bootstrap: o.bootstrapClasspath == null ? [] : o.bootstrapClasspath.files.collect { it.absolutePath },
                    processors: o.annotationProcessorPath == null ? [] : o.annotationProcessorPath.files.collect { it.absolutePath },
                    args: o.allCompilerArgs,
                    sources: t.source.files.collect { it.absolutePath }.sort()
                ]
            }
            def output = new File(%s)
            if (output.exists()) throw new GradleException('compiler evidence already exists')
            output.setText(JsonOutput.toJson(result), 'UTF-8')
        }
    }
}
""" % (json.dumps(str(root)), json.dumps(str(out))), encoding='utf-8')
    return script, out

def source_replay(label, config, sources, jar, owners, folder, env, step, logs, deadline):
    # Use the actual configured JDK, Android boot path, dependency classpath
    # and debug/compiler flags; sibling classes come from the exact old
    # classes.jar with only the target family omitted. No dependency download
    # or annotation processing is allowed in this independent javac.
    emit('LIBASS_STATE_ACTUAL_JAVA_COMPILE_CONFIGURATION', {
        'label': label, 'compiler': config['compiler'], 'source': config['source'],
        'target': config['target'], 'release': config['release'],
        'encoding': config['encoding'], 'debug': config['debug'],
        'debugLevel': config['debugLevel'], 'args': config['args'],
        'processors': config['processors'], 'bootstrap': config['bootstrap'],
        'classpath': config['classpath']})
    require(Path(config['compiler']).resolve() == Path(env['JAVA_HOME']).resolve()
            and config['source'] in ('1.8', '8') and config['target'] in ('1.8', '8')
            and config['release'] is None and not config['processors'],
            label + ' actual JavaCompile contract drift')
    extra = config['args']
    require(isinstance(extra, list) and all(isinstance(a, str) and
            (re.fullmatch(r'-Xlint(?::[-A-Za-z0-9_,]+)?', a)
             or a in ('-parameters', '-Werror', '-nowarn', '-XDuseUnsharedTable=true',
                      '-XDstringConcat=inline', '-proc:none')) for a in extra),
            label + ' unreviewed actual Javac args ' + repr(extra))
    require(config['encoding'] in (None, 'UTF-8', 'utf-8')
            and config['debugLevel'] in (None, 'source,lines,vars', 'lines,vars,source',
                                         'lines,source', 'source,lines', 'lines', 'vars', 'source', 'none'),
            label + ' debug/encoding configuration drift')
    cp = [Path(p) for p in config['classpath']]
    boot = [Path(p) for p in config['bootstrap']]
    require(cp and boot and all(p.is_absolute() and p.exists() for p in cp + boot),
            label + ' actual dependency/boot paths absent')
    directory = folder / label
    directory.mkdir()
    sibling = directory / 'siblings.jar'
    with ZipFile(BytesIO(jar)) as original, ZipFile(sibling, 'x', compression=ZIP_STORED) as dest:
        for name in original.namelist():
            if name.endswith('.class') and name not in family({name}, owners):
                dest.writestr(name, original.read(name))
    target = directory / 'classes'
    target.mkdir()
    debug = '-g:none' if not config['debug'] else (
        '-g:' + config['debugLevel'] if config['debugLevel'] else '-g')
    cmd = [Path(env['JAVA_HOME']) / 'bin/javac', '-source', '8', '-target', '8',
           '-encoding', config['encoding'] or 'UTF-8', debug, '-proc:none', '-implicit:none',
           '-sourcepath', '', '-classpath', os.pathsep.join(map(str, [sibling, *cp])),
           '-bootclasspath', os.pathsep.join(map(str, boot)), '-d', target,
           *[a for a in extra if a != '-proc:none'], *sources]
    emit('LIBASS_STATE_JAVAC_REPLAY_INPUT', {'label': label,
         'jdk': config['compiler'], 'source': config['source'], 'target': config['target'],
         'debug': debug, 'args': extra, 'classpath_entries': len(cp), 'boot_entries': len(boot),
         'sources': {p.name: digest(p.read_bytes()) for p in sources}})
    step(label, cmd, directory, env, logs, deadline, 120)
    result = {p.relative_to(target).as_posix(): p.read_bytes()
              for p in target.rglob('*.class')}
    require(result and set(result) == family(result, owners), label + ' extra witness output')
    emit('LIBASS_STATE_INDEPENDENT_JAVAC_CLASSES', {'label': label,
         'classes': {n: digest(v) for n, v in sorted(result.items())}})
    return result

def abi_report(label, name, before, after, folder, env, step, logs, deadline):
    # Diagnostic exact ABI changes; these are not the approval mechanism.
    # The independent full class bytes must match before this report is used.
    rows = []
    for side, data in (('old', before), ('new', after)):
        path = folder / (side + '-' + name.rsplit('/', 1)[-1])
        path.write_bytes(data)
        tag = label + '-' + side + '-' + name.rsplit('/', 1)[-1]
        step(tag, [Path(env['JAVA_HOME']) / 'bin/javap', '-p', '-s', path],
             folder, env, logs, deadline, 30)
        rows.append((logs / (tag + '.log')).read_text(errors='strict').splitlines())
    delta = list(difflib.unified_diff(rows[0], rows[1], fromfile='old', tofile='new', lineterm=''))
    require(len(delta) <= 256, 'ABI change report too large ' + name)
    emit('LIBASS_STATE_SOURCE_REPLAY_ABI_DELTA', {'class': name, 'diff': delta})

def selftest(delta):
    # The proof must reject a missing/extra class, a disguised synthetic
    # marker, different compiler bytes, any unrelated class or payload drift.
    a, b, m = 'A.class', 'B.class', 'A$1.class'
    old, new = {a: b'old'}, {a: b'old', b: b'new'}
    require_witness({b: b'new'}, {b: b'new'}, {b}, m, 'fixture')
    require_witness({b: b'new', m: b'marker'}, {b: b'new', m: b'marker'}, {b}, m, 'fixture')
    def shared(left, right, metadata=None, payload=None):
        delta(({n: digest(v) for n, v in left.items()}, {'META-INF/test': 'x'}, {'jni/test.so': 'y'}),
              ({n: digest(v) for n, v in right.items()},
               {'META-INF/test': 'x'} if metadata is None else metadata,
               {'jni/test.so': 'y'} if payload is None else payload), {b}, set())
    shared(old, new)
    def minimal_marker(flags=0x1020, version=52, internal='A$1', method_count=0):
        def utf(value):
            data = value.encode('ascii')
            return b'\x01' + struct.pack('>H', len(data)) + data
        pool = utf(internal) + b'\x07\x00\x01' + utf('java/lang/Object') + b'\x07\x00\x03'
        return (b'\xca\xfe\xba\xbe' + struct.pack('>HHH', 0, version, 5) + pool
                + struct.pack('>HHHHHHH', flags, 2, 4, 0, 0, method_count, 0))
    marker_identity(minimal_marker(), m)
    mutants = [
        lambda: require_witness({}, {b: b'new'}, {b}, m, 'missing'),
        lambda: require_witness({b: b'new', m: b'marker'}, {b: b'new'}, {b}, m, 'unproved marker'),
        lambda: require_witness({b: b'new', 'A$2.class': b'x'}, {b: b'new', 'A$2.class': b'x'}, {b}, m, 'wrong marker'),
        lambda: require_witness({b: b'changed'}, {b: b'new'}, {b}, m, 'wrong bytes'),
        lambda: require_witness({b: b'new'}, {}, {b}, m, 'missing replay'),
        lambda: marker_identity(b'not a class', m),
        lambda: marker_identity(minimal_marker(flags=0x0020), m),
        lambda: marker_identity(minimal_marker(version=61), m),
        lambda: marker_identity(minimal_marker(internal='Other$1'), m),
        lambda: marker_identity(minimal_marker(method_count=1), m),
        lambda: marker_identity(minimal_marker() + b'x', m),
        lambda: require_witness({b: b'new', m: b'wrong'},
                                {b: b'new', m: b'marker'}, {b}, m, 'marker bytes'),
        lambda: shared(old, {b: b'new'}),
        lambda: shared(old, {a: b'changed', b: b'new'}),
        lambda: shared(old, {**new, 'unrelated.class': b'x'}),
        lambda: shared(old, new, {'META-INF/test': 'changed'}),
        lambda: shared(old, new, payload={'jni/test.so': 'changed'}),
    ]
    for index, action in enumerate(mutants):
        try:
            action()
        except RuntimeError:
            continue
        raise RuntimeError('libass class evidence mutant accepted ' + str(index))
    print('PASS_LIBASS_STATE_CLASS_PROOF_SELFTEST', 4, len(mutants), flush=True)
