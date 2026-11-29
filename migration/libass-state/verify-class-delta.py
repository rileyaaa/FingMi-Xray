#!/usr/bin/env python3
"""Exact scoped class provenance for the two libass-state AARs.

Report both actual archives before any delta rejection. The only extra class
identity under consideration is the Java 8 compiler's per-owner $1 marker.
All changed existing Matroska classes require an independent byte-for-byte
javac replay of the original and exact projected source. No prefix exemption.
"""
import copy
import difflib
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import struct
import tempfile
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

def capture_script(root, work, modules=('lib-extractor', 'lib-exoplayer')):
    require(modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',)), 'unexpected capture module closure')
    # Observe real JavaCompile inputs in that same task, immediately before
    # and after its compiler action. No compiler flags, dependencies, SDK or
    # production output are edited; no second Gradle configuration invocation.
    out = work / 'libass-state-compiler-inputs'
    out.mkdir()
    script = work / 'libass-state-compiler-inputs.gradle'
    script.write_text("""
import groovy.json.JsonOutput
import java.nio.file.Files
import java.security.MessageDigest
import org.gradle.api.tasks.compile.JavaCompile

def hashFile = { File f ->
    def digest = MessageDigest.getInstance('SHA-256')
    f.withInputStream { stream ->
        byte[] buffer = new byte[65536]
        int n
        while ((n = stream.read(buffer)) != -1) digest.update(buffer, 0, n)
    }
    digest.digest().encodeHex().toString()
}
def observe = { File f ->
    def row = [path: f.absolutePath, canonical: f.canonicalPath,
               symlink: Files.isSymbolicLink(f.toPath())]
    if (f.isFile()) {
        row.kind = 'file'
        row.bytes = f.length()
        row.sha256 = hashFile(f)
    } else if (f.isDirectory()) {
        row.kind = 'directory'
        def members = []
        def walk = Files.walk(f.toPath())
        try {
            walk.forEach { p ->
                if (p != f.toPath()) {
                    if (Files.isSymbolicLink(p)) throw new GradleException('classpath directory member symlink: ' + p)
                    if (Files.isRegularFile(p)) {
                        if (members.size() >= 10000) throw new GradleException('classpath member bound')
                        members.add([name: f.toPath().relativize(p).toString(),
                                     bytes: Files.size(p), sha256: hashFile(p.toFile())])
                    } else if (!Files.isDirectory(p)) {
                        throw new GradleException('classpath directory member type: ' + p)
                    }
                }
            }
        } finally {
            walk.close()
        }
        row.members = members.sort { it.name }
    } else {
        row.kind = row.symlink || f.exists() ? 'other' : 'absent'
    }
    row
}
gradle.projectsEvaluated {
    def root = gradle.rootProject
    if (root.projectDir.canonicalPath != %s) return
    %s.each { name ->
        def project = root.project(':' + name)
        def t = project.tasks.named('compileReleaseJavaWithJavac', JavaCompile).get()
        def k = project.tasks.named('compileReleaseKotlin').get()
        def snapshot = {
            def o = t.options
            def cp = t.classpath.files.toList()
            def boot = o.bootstrapClasspath == null ? [] : o.bootstrapClasspath.files.toList()
            def kt = k.state
            [
                task: t.path,
                compiler: t.javaCompiler.get().metadata.installationPath.asFile.canonicalPath,
                source: t.sourceCompatibility, target: t.targetCompatibility,
                release: o.release.orNull, encoding: o.encoding,
                debug: o.debug, debugLevel: o.debugOptions.debugLevel,
                classpath: cp.collect { it.absolutePath },
                bootstrap: boot.collect { it.absolutePath },
                classpathEvidence: cp.collect { observe(it) },
                bootstrapEvidence: boot.collect { observe(it) },
                processors: o.annotationProcessorPath == null ? [] : o.annotationProcessorPath.files.collect { it.absolutePath },
                args: o.allCompilerArgs,
                sources: t.source.files.collect { it.absolutePath }.sort(),
                kotlin: [
                    task: k.path, executed: kt.executed, skipped: kt.skipped,
                    noSource: kt.noSource, skipMessage: kt.skipMessage,
                    failure: kt.failure == null ? null : kt.failure.class.name,
                    outputs: k.outputs.files.files.collect { it.absolutePath }.sort(),
                    kotlinSources: k.inputs.sourceFiles.files.findAll {
                        it.isFile() && (it.name.endsWith('.kt') || it.name.endsWith('.kts'))
                    }.collect { it.absolutePath }.sort()
                ]
            ]
        }
        def before = null
        def error = null
        t.doFirst {
            try {
                before = snapshot()
                println('LIBASS_STATE_JAVAC_TASK_BEFORE ' + JsonOutput.toJson(before.findAll { key, value -> key != 'sources' }))
            } catch (Exception e) {
                error = e.class.name + ': ' + e.message
                println('LIBASS_STATE_JAVAC_CAPTURE_FAILED ' + name + ' ' + error)
            }
        }
        t.doLast {
            def after = null
            try {
                after = snapshot()
                println('LIBASS_STATE_JAVAC_TASK_AFTER ' + JsonOutput.toJson(after.findAll { key, value -> key != 'sources' }))
            } catch (Exception e) {
                error = (error == null ? '' : error + '; ') + e.class.name + ': ' + e.message
                println('LIBASS_STATE_JAVAC_CAPTURE_FAILED ' + name + ' ' + error)
            }
            def output = new File(%s, name + '.json')
            if (output.exists()) throw new GradleException('compiler task evidence already exists')
            output.setText(JsonOutput.toJson([before: before, after: after, error: error]), 'UTF-8')
        }
    }
}
""" % (json.dumps(str(root)), repr(list(modules)), json.dumps(str(out))), encoding='utf-8')
    return script, out

def observe_path(path):
    p = Path(path)
    row = {'path': path, 'canonical': str(p.resolve()), 'symlink': p.is_symlink()}
    if p.is_file():
        row.update(kind='file', bytes=p.stat().st_size, sha256=hash_file(p))
    elif p.is_dir():
        members = []
        for child in sorted(p.rglob('*')):
            require(not child.is_symlink(), 'classpath directory member symlink ' + str(child))
            if child.is_file():
                require(len(members) < 10000, 'classpath member bound')
                members.append({'name': child.relative_to(p).as_posix(),
                                'bytes': child.stat().st_size, 'sha256': hash_file(child)})
            else:
                require(child.is_dir(), 'classpath directory member type ' + str(child))
        row.update(kind='directory', members=sorted(members, key=lambda x: x['name']))
    else:
        row['kind'] = 'other' if p.is_symlink() or p.exists() else 'absent'
    return row

def hash_file(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def verified_paths(config, root, module, sdk, label):
    # Keep the exact captured path order, including a proved nonexistent
    # NO-SOURCE output. Do not create a placeholder, skip a dependency,
    # substitute a jar, or filter the actual classpath.
    require(module in ('lib-exoplayer', 'lib-extractor', 'lib-ui'), 'unexpected JavaCompile module')
    require(config['task'] == ':' + module + ':compileReleaseJavaWithJavac',
            label + ' JavaCompile task identity')
    cp, boot = config['classpath'], config['bootstrap']
    require(cp and boot == [str(sdk / 'platforms/android-36/android.jar'),
                            str(sdk / 'build-tools/36.0.0/core-lambda-stubs.jar')],
            label + ' actual fixed SDK bootclasspath identity')
    missing = []
    problems = []
    for role, paths, rows in (('classpath', cp, config['classpathEvidence']),
                              ('bootstrap', boot, config['bootstrapEvidence'])):
        require(len(paths) == len(rows) and len(set(paths)) == len(paths)
                and [row['path'] for row in rows] == paths,
                label + ' ordered input evidence closure ' + role)
        for index, row in enumerate(rows):
            p = Path(row['path'])
            if not p.is_absolute():
                problems.append((role, index, row['path'], 'nonabsolute'))
                continue
            actual = observe_path(row['path'])
            if row != actual:
                emit('LIBASS_STATE_JAVAC_INPUT_DRIFT',
                     {'label': label, 'role': role, 'index': index, 'captured': row, 'actual': actual})
                problems.append((role, index, row['path'], 'changed since actual compiler'))
            if row['kind'] == 'absent':
                missing.append((role, index, row['path']))
            elif row['kind'] not in ('file', 'directory') or row['symlink'] or (
                    role == 'bootstrap' and row['kind'] != 'file'):
                problems.append((role, index, row['path'], 'invalid input type'))
    emit('LIBASS_STATE_JAVAC_MISSING_INPUTS', {
        'label': label, 'missing': [{'role': role, 'index': index, 'path': path}
                                    for role, index, path in missing],
        'problems': problems, 'kotlin': config['kotlin']})
    require(not problems, label + ' actual compiler input identity drift')
    if missing:
        expected = str(root / 'libraries' / module.removeprefix('lib-') /
            'buildout/intermediates/built_in_kotlinc/release/compileReleaseKotlin/classes')
        k = config['kotlin']
        require(len(missing) == 1 and missing[0][0] == 'classpath'
                and missing[0][2] == expected
                and k['task'] == ':' + module + ':compileReleaseKotlin'
                and k['executed'] is True and k['skipped'] is True
                and k['noSource'] is True and k['skipMessage'] == 'NO-SOURCE'
                and k['failure'] is None and not k['kotlinSources']
                and expected in k['outputs'] and not Path(expected).exists()
                and not Path(expected).is_symlink(),
                label + ' missing input not proved same-task NO-SOURCE Kotlin output')
        emit('PASS_LIBASS_STATE_EXACT_NO_SOURCE_OUTPUT_PATH', {
            'label': label, 'task': k['task'], 'path': expected,
            'classpath_index': missing[0][1], 'preserved': True})
    return [Path(p) for p in cp], [Path(p) for p in boot]

def load_capture(out, module, root, sdk):
    path = out / (module + '.json')
    require(path.is_file() and not path.is_symlink(), 'actual JavaCompile task capture missing ' + module)
    document = json.loads(path.read_bytes())
    require(set(document) == {'before', 'after', 'error'} and document['error'] is None
            and isinstance(document['before'], dict) and isinstance(document['after'], dict),
            'actual JavaCompile task capture failed ' + module + ': ' + str(document.get('error')))
    if document['before'] != document['after']:
        changed = [key for key in sorted(set(document['before']) | set(document['after']))
                   if document['before'].get(key) != document['after'].get(key)]
        emit('LIBASS_STATE_JAVAC_BEFORE_AFTER_DRIFT', {'module': module, 'fields': changed})
        require(False, 'actual JavaCompile input changed within task ' + module)
    config = document['before']
    verified_paths(config, root, module, sdk, module + '-same-task')
    print('PASS_LIBASS_STATE_SAME_TASK_JAVAC_INPUTS', module, len(config['classpath']),
          len(config['bootstrap']), 'BEFORE_AFTER_BYTES_EQUAL', flush=True)
    return config

def input_path_selftest():
    # Synthetic local files exercise the guard only; none is a production SDK
    # or dependency and none is passed to Javac.
    with tempfile.TemporaryDirectory(prefix='libass-input-guard-') as tmp:
        root = Path(tmp).resolve()
        sdk = root / 'sdk'
        boot = [sdk / 'platforms/android-36/android.jar', sdk / 'build-tools/36.0.0/core-lambda-stubs.jar']
        dep = root / 'real-input.jar'
        for p in [dep, *boot]:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'synthetic guard fixture')
        absent = root / 'libraries/exoplayer/buildout/intermediates/built_in_kotlinc/release/compileReleaseKotlin/classes'
        config = {'task': ':lib-exoplayer:compileReleaseJavaWithJavac',
                  'classpath': [str(dep), str(absent)], 'bootstrap': list(map(str, boot)),
                  'classpathEvidence': [observe_path(str(dep)), observe_path(str(absent))],
                  'bootstrapEvidence': [observe_path(str(p)) for p in boot],
                  'kotlin': {'task': ':lib-exoplayer:compileReleaseKotlin', 'executed': True,
                             'skipped': True, 'noSource': True, 'skipMessage': 'NO-SOURCE',
                             'failure': None, 'outputs': [str(absent)], 'kotlinSources': []}}
        cp, bp = verified_paths(config, root, 'lib-exoplayer', sdk, 'fixture-exact-absent')
        require(cp == [dep, absent] and bp == boot and not absent.exists(), 'fixture path preservation')
        present = copy.deepcopy(config)
        present['classpath'] = [str(dep)]
        present['classpathEvidence'] = [observe_path(str(dep))]
        verified_paths(present, root, 'lib-exoplayer', sdk, 'fixture-all-present')
        mutants = []
        def changed(fn):
            mutant = copy.deepcopy(config)
            fn(mutant)
            mutants.append(mutant)
        for key, value in (('noSource', False), ('executed', False), ('skipped', False),
                           ('skipMessage', 'UP-TO-DATE'), ('outputs', []),
                           ('kotlinSources', ['/fixture/source.kt']),
                           ('failure', 'fixture'), ('task', ':lib-extractor:compileReleaseKotlin')):
            changed(lambda c, key=key, value=value: c['kotlin'].__setitem__(key, value))
        changed(lambda c: c['classpathEvidence'].pop())
        changed(lambda c: c['bootstrapEvidence'][0].__setitem__('sha256', '0' * 64))
        changed(lambda c: c['classpathEvidence'][0].__setitem__('sha256', '0' * 64))
        def wrong_absent(c):
            p = root / 'missing-real.jar'
            c['classpath'][1] = str(p)
            c['classpathEvidence'][1] = observe_path(str(p))
            c['kotlin']['outputs'] = [str(p)]
        changed(wrong_absent)
        changed(lambda c: c['bootstrap'].__setitem__(0, str(root / 'other-sdk.jar')))
        for i, mutant in enumerate(mutants):
            try:
                verified_paths(mutant, root, 'lib-exoplayer', sdk, 'fixture-mutant-' + str(i))
            except RuntimeError:
                continue
            raise RuntimeError('libass input path mutant accepted ' + str(i))
        # Actual disappearance of an ordinary jar and a boot jar is not
        # treated as a NO-SOURCE output, even with a matching absence record.
        for p, key, index in ((dep, 'classpathEvidence', 0), (boot[0], 'bootstrapEvidence', 0)):
            saved = p.read_bytes()
            p.unlink()
            mutant = copy.deepcopy(config)
            mutant[key][index] = observe_path(str(p))
            try:
                verified_paths(mutant, root, 'lib-exoplayer', sdk, 'fixture-actual-missing-' + p.name)
            except RuntimeError:
                pass
            else:
                raise RuntimeError('libass missing real input accepted ' + str(p))
            finally:
                p.write_bytes(saved)
        print('PASS_LIBASS_STATE_JAVAC_PATH_SELFTEST', 2, len(mutants) + 2, flush=True)

def source_replay(label, config, sources, jar, owners, folder, env, step, logs, deadline, root, module):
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
    sdk = Path(env['ANDROID_HOME'])
    cp, boot = verified_paths(config, root, module, sdk, label)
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
    verified_paths(config, root, module, sdk, label + '-after-replay')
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
