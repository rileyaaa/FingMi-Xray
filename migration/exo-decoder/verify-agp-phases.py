#!/usr/bin/env python3
"""Same-stage raw Javac and actual AGP typedef packaging proof, only for Exo decoder."""
import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_STORED

EXO = 'androidx/media3/exoplayer/'
OUTER = EXO + 'mediacodec/MediaCodecRenderer.class'
SELECTOR_OUTER = EXO + 'trackselection/DefaultTrackSelector.class'
# Fixed Media3 SOURCE-retention @IntDef families: the actual AGP 9.0.1
# transformation in run 46842536483 removed these five classes and rewrote
# precisely the two enclosing classes.
TYPEDEF_OWNERS = {
    OUTER: {EXO + 'mediacodec/MediaCodecRenderer$' + n + '.class' for n in (
        'ReconfigurationState', 'DrainState', 'DrainAction', 'AdaptationWorkaroundMode')},
    SELECTOR_OUTER: {EXO + 'trackselection/DefaultTrackSelector$SelectionEligibility.class'},
}
TYPEDEFS = set().union(*TYPEDEF_OWNERS.values())
OUTERS = set(TYPEDEF_OWNERS)
# Actual ordinary-cue baseline/projected witness (run 46842536483 L8570/L8775).
RENDERER_WITNESS = TYPEDEF_OWNERS[OUTER] | {OUTER} | {
    OUTER.removesuffix('.class') + '$' + n + '.class' for n in (
        '1', 'Api31', 'DecoderInitializationException',
        'MediaCodecRendererCodecAdapterListener', 'OutputStreamInfo')}
# The scoped content-type caller uses the same renderer delta policy and
# also captures these exact five production classes, all byte-identical.
CONTENT_TYPE_WITNESS = {EXO + 'source/' + n + '.class' for n in (
    'ContentTypeProbe', 'ContentTypeResolvingMediaSource',
    'ContentTypeResolvingMediaSource$Factory', 'ContentTypeResolvingMediaSource$Probe',
    'ContentTypeResolvingMediaSource$ItemIdentityTimeline')}
QUEUE_SOURCE = 'libraries/exoplayer/src/main/java/' + EXO + 'MediaPeriodQueue.java'
QUEUE_BLOB = 'b694ff810f595327247ae2de01af5c094d76c4b7'
QUEUE = EXO + 'MediaPeriodQueue.class'
QUEUE_TYPEDEF = EXO + 'MediaPeriodQueue$UpdatePeriodQueueResult.class'
MAX_CLASSES = 4096
MAX_CLASS_BYTES = 128 * 1024 * 1024


def require(ok, why):
    if not ok:
        raise RuntimeError('Exo compiler/packaging evidence: ' + why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def report(label, left, right):
    names = sorted(set(left) | set(right))
    require(len(names) <= 256, 'family report bound')
    for n in names:
        print('EXO_DECODER_CLASS_PHASE', json.dumps(dict(label=label, name=n,
            before_sha256=left.get(n), after_sha256=right.get(n)), sort_keys=True), flush=True)
    return set(left) - set(right), set(right) - set(left), {
        n for n in set(left) & set(right) if left[n] != right[n]}


def equal(label, left, right):
    delta = report(label, left, right)
    require(not any(delta), label + ' exact family mismatch')


def disk(root, aar, proof, owners):
    directory = aar.parent.parent.parent / 'intermediates/javac/release/compileReleaseJavaWithJavac/classes'
    require(directory.is_dir() and directory.resolve() == directory and directory.is_relative_to(root),
            'actual compiler directory')
    result = {}
    for owner in owners:
        p = directory / (owner + '.class')
        for q in p.parent.glob(p.stem + '*.class'):
            name = q.relative_to(directory).as_posix()
            if name in proof['family']({name}, {owner}):
                require(q.is_file() and q.resolve() == q, 'raw class path')
                result[name] = sha(q.read_bytes())
    require(result, 'empty raw family')
    return result


def snapshot(root, aar, proof, ops, owners, label):
    raw = disk(root, aar, proof, owners)
    archive = ops['archive'](aar)
    packed = {n: archive[1][0][n] for n in proof['family'](archive[1][0], owners)}
    report(label + '-raw-versus-aar', raw, packed)
    return raw, packed


def install(root, scratch, proof, owners):
    # Reuse the fixed JavaCompile input capture verbatim; add output observations
    # in a separate init script. No task inputs, outputs, compiler or recipe
    # are altered. The original AGP transformer runs only on byte-array copies.
    script, inputs = proof['capture_script'](root, scratch, modules=('lib-exoplayer',))
    trace = scratch / 'phase.json'
    phase = scratch / 'phase.gradle'
    phase.write_text("""
import groovy.json.JsonOutput
import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.ZipFile
import org.gradle.api.tasks.compile.JavaCompile

gradle.projectsEvaluated {
    def root = gradle.rootProject
    if (root.projectDir.canonicalPath != %s) return
    def p = root.project(':lib-exoplayer')
    def javac = p.tasks.named('compileReleaseJavaWithJavac', JavaCompile).get()
    def pack = p.tasks.named('syncReleaseLibJars').get()
    def owners = %s
    def belongs = { String name -> owners.any { o ->
        name == o + '.class' || (name.startsWith(o + '$') && name.endsWith('.class'))
    } }
    def hash = { byte[] b -> MessageDigest.getInstance('SHA-256').digest(b).encodeHex().toString() }
    def raw = {
        File dir = javac.destinationDirectory.get().asFile.canonicalFile
        if (!dir.isDirectory()) throw new GradleException('actual Javac destination missing')
        def rows = new TreeMap()
        long total = 0
        def paths = Files.walk(dir.toPath())
        try {
            paths.forEach { path ->
                if (Files.isSymbolicLink(path)) throw new GradleException('raw class symlink')
                if (Files.isRegularFile(path) && path.toString().endsWith('.class')) {
                    def name = dir.toPath().relativize(path).toString()
                    total += Files.size(path)
                    if (rows.size() >= 4096 || total > 134217728L)
                        throw new GradleException('raw compiler class bound')
                    rows[name] = path.toFile().bytes
                }
            }
        } finally {
            paths.close()
        }
        if (rows.isEmpty()) throw new GradleException('empty raw compiler class tree')
        rows
    }
    def family = { rows -> rows.findAll { n, b -> belongs(n) } }
    def hashes = { rows -> rows.collectEntries { n,b -> [(n):hash(b)] } }
    def result = [:]
    def write = {
        new File(%s).setText(JsonOutput.toJson(result), 'UTF-8')
        // Full hash maps stay in owned scratch. Keep stdout bounded.
        def compact = result.findAll { key, value -> !key.endsWith('All') }
        compact.allClassCounts = result.findAll { key, value -> key.endsWith('All') }
            .collectEntries { key, value -> [(key): value.size()] }
        println('EXO_DECODER_AGP_PHASE ' + JsonOutput.toJson(compact))
    }
    javac.doLast {
        result.javacAll = hashes(raw())
        result.javac = family(result.javacAll)
        result.javacTask = javac.path
        write()
    }
    pack.doFirst {
        result.packTask = pack.path
        def loader = pack.class.classLoader
        def type = loader.loadClass('com.android.build.gradle.internal.tasks.LibraryAarJarsTask')
        if (!type.isInstance(pack)) throw new GradleException('unexpected AGP packaging task')
        def version = loader.loadClass('com.android.Version').getField('ANDROID_GRADLE_PLUGIN_VERSION').get(null)
        if (version != '9.0.1') throw new GradleException('unexpected AGP version ' + version)
        result.agp = version
        def rows = raw()
        result.packInputAll = hashes(rows)
        result.packInput = family(result.packInputAll)
        write()
        File javacDir = javac.destinationDirectory.get().asFile.canonicalFile
        if (!pack.inputs.files.files.any { it.canonicalFile == javacDir })
            throw new GradleException('Javac destination is not the actual packaging task input')
        result.packInputDirectory = root.projectDir.toPath().relativize(javacDir.toPath()).toString()
        // Actual task-owned recipe, not an independently fabricated deletion list.
        File recipe = pack.typedefRecipe.get().asFile
        def annotations = p.tasks.named('extractReleaseAnnotations').get()
        if (!recipe.isFile() || recipe.length() > 65536 || recipe.canonicalFile != recipe.absoluteFile ||
            !pack.inputs.files.files.any { it.canonicalFile == recipe } ||
            !annotations.outputs.files.files.any { it.canonicalFile == recipe })
            throw new GradleException('actual typedef recipe input/output ownership absent')
        result.recipeSha256 = hash(recipe.bytes)
        result.recipe = recipe.readLines('UTF-8')
        result.recipeTask = annotations.path
        if (result.recipe.size() > 512) throw new GradleException('typedef recipe row bound')
        write()
        def cls = loader.loadClass('com.android.tools.lint.typedefs.TypedefRemover')
        def remover = cls.getConstructor().newInstance()
        cls.getMethod('setTypedefFile', File).invoke(remover, recipe)
        def method = cls.getMethod('filter', String, InputStream)
        result.transformerClass = cls.name
        result.transformerClassSha256 = cls.getResourceAsStream('TypedefRemover.class').withCloseable { hash(it.bytes) }
        def transformed = new TreeMap()
        rows.each { n, b ->
            def stream = method.invoke(remover, n, new ByteArrayInputStream(b))
            if (stream != null) stream.withCloseable { transformed[n] = hash(it.bytes) }
        }
        result.transformedAll = transformed
        result.transformed = family(transformed)
        write()
    }
    pack.doLast {
        def rows = new TreeMap()
        File jar = pack.mainClassLocation.get().asFile
        if (!pack.outputs.files.files.any { it.canonicalFile == jar.canonicalFile })
            throw new GradleException('classes.jar is not the actual packaging task output')
        new ZipFile(jar).withCloseable { z ->
            z.entries().each { entry ->
                if (entry.name.endsWith('.class')) {
                    if (rows.size() >= 4096) throw new GradleException('packed class bound')
                    if (rows.containsKey(entry.name)) throw new GradleException('duplicate packed class')
                    rows[entry.name] = z.getInputStream(entry).withCloseable { hash(it.bytes) }
                }
            }
        }
        result.packOutputAll = rows
        result.packOutput = family(rows)
        result.packInputAfterAll = hashes(raw())
        result.packInputAfter = family(result.packInputAfterAll)
        write()
    }
}
""" % (json.dumps(str(root)), json.dumps(sorted(owners)), json.dumps(str(trace))), encoding='utf-8')
    return script, inputs, phase, trace


def _validate(trace, raw, packed, typedefs, outers, policy):
    require(trace.is_file() and trace.resolve() == trace, 'actual phase trace missing')
    result = json.loads(trace.read_bytes())
    require(result.get('javacTask') == ':lib-exoplayer:compileReleaseJavaWithJavac'
            and result.get('packTask') == ':lib-exoplayer:syncReleaseLibJars'
            and result.get('recipeTask') == ':lib-exoplayer:extractReleaseAnnotations'
            and result.get('packInputDirectory') ==
                'libraries/exoplayer/buildout/intermediates/javac/release/compileReleaseJavaWithJavac/classes'
            and result.get('agp') == '9.0.1'
            and result.get('transformerClass') == 'com.android.tools.lint.typedefs.TypedefRemover',
            'task/transformer provenance')
    for label, a, b in (
        ('javac-to-pack-input', result['javac'], result['packInput']),
        ('pack-input-stable', result['packInput'], result['packInputAfter']),
        ('pack-input-to-disk', result['packInputAfter'], raw),
        ('real-transform-to-pack-output', result['transformed'], result['packOutput']),
        ('pack-output-to-aar', result['packOutput'], packed),
    ):
        equal(label, a, b)
    removed, added, changed = report('raw-to-real-transform', raw, packed)
    # The actual recipe and transformer must reproduce this exact family.
    # No wildcard exceptions, no unrelated owner drift.
    print('EXO_DECODER_EXACT_PACKAGING_DELTA', json.dumps(dict(
        policy=policy, added=sorted(added), removed=sorted(removed), changed=sorted(changed)),
        sort_keys=True), flush=True)
    require(typedefs | outers <= set(raw), 'fixed typedef compiler family missing')
    declared = {row[2:] + '.class' for row in result['recipe'] if row.startswith('D ')}
    require(declared & set(raw) == removed, 'actual typedef recipe removal differs from raw/packed delta')
    require(not added and removed == typedefs and changed == outers,
            'unreviewed packaging delta')
    print('PASS_EXO_DECODER_EXACT_PACKAGING_STAGE', len(raw), len(packed), sorted(removed),
          sorted(changed), policy, flush=True)
    return result


def validate_decoder(trace, raw, packed):
    return _validate(trace, raw, packed, TYPEDEFS, OUTERS, 'decoder-family')


def validate_renderer_witness(trace, raw, packed):
    require(set(raw) == RENDERER_WITNESS, 'fixed ordinary-cue renderer witness inventory')
    return _validate(trace, raw, packed, TYPEDEF_OWNERS[OUTER], {OUTER}, 'ordinary-cue-renderer')


def validate_content_type_witness(trace, raw, packed):
    require(set(raw) == RENDERER_WITNESS | CONTENT_TYPE_WITNESS,
            'fixed content-type renderer and source witness inventory')
    return _validate(trace, raw, packed, TYPEDEF_OWNERS[OUTER], {OUTER}, 'content-type-renderer')


def all_equal(label, left, right):
    require(isinstance(left, dict) and isinstance(right, dict)
            and 0 < len(left) <= MAX_CLASSES and 0 < len(right) <= MAX_CLASSES,
            label + ' full class inventory bound')
    differences = sorted(n for n in set(left) | set(right) if left.get(n) != right.get(n))
    if differences:
        report(label, {n: left[n] for n in differences if n in left},
               {n: right[n] for n in differences if n in right})
    require(not differences, label + ' full class identity mismatch')
    print('EXO_DECODER_FULL_CLASS_IDENTITY', label, len(left),
          sha(json.dumps(left, sort_keys=True, separators=(',', ':')).encode()), flush=True)


def class_archive(rows):
    # Only a transient replay input. No production classes.jar is edited.
    require(0 < len(rows) <= MAX_CLASSES and sum(map(len, rows.values())) <= MAX_CLASS_BYTES,
            'raw compiler archive bound')
    with BytesIO() as stream:
        with ZipFile(stream, 'w', compression=ZIP_STORED) as out:
            for name, raw in sorted(rows.items()):
                require(name.endswith('.class') and all(part not in ('', '.', '..')
                        for part in name.split('/')) and chr(92) not in name and chr(0) not in name
                        and raw[:4] == b'\xca\xfe\xba\xbe', 'invalid raw class member ' + name)
                out.writestr(ZipInfo(name), raw)
        return stream.getvalue()


def full_phase(phase, raw, packed, label):
    # All sibling bytes, not just the selected target family, must be from
    # the same real JavaCompile and packaging task. No AAR or class is patched.
    for name, observed in (
        ('javacAll', raw), ('packInputAll', raw), ('packInputAfterAll', raw),
        ('transformedAll', packed), ('packOutputAll', packed),
    ):
        all_equal(label + '-' + name, phase[name], observed)
    declared = {line[2:] + '.class' for line in phase['recipe'] if line.startswith('D ')}
    require(set(packed) <= set(raw) and set(raw) - set(packed) == declared & set(raw),
            label + ' full recipe/class inventory mismatch')
    require(QUEUE in raw and QUEUE in packed and QUEUE_TYPEDEF in raw
            and QUEUE_TYPEDEF not in packed and QUEUE_TYPEDEF in declared,
            label + ' actual queue typedef phase evidence missing')
    report(label + '-queue-typedef',
           {n: v for n, v in raw.items() if n in (QUEUE, QUEUE_TYPEDEF)},
           {n: v for n, v in packed.items() if n in (QUEUE, QUEUE_TYPEDEF)})
    print('PASS_EXO_DECODER_RAW_SIBLING_PHASE', label, len(raw), len(packed),
          'ACTUAL_COMPILER_INPUT_NOT_AAR_REPLACEMENT', flush=True)


def raw_sibling_archive(root, aar, config, phase, packed, label):
    queue = root / QUEUE_SOURCE
    require(queue.is_file() and queue.resolve() == queue and str(queue) in config['sources'],
            'fixed queue must belong to the actual same-task JavaCompile')
    source = queue.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(source) + source).hexdigest() == QUEUE_BLOB,
            'fixed MediaPeriodQueue source drift')
    directory = aar.parent.parent.parent / 'intermediates/javac/release/compileReleaseJavaWithJavac/classes'
    require(directory.is_dir() and directory.resolve() == directory and directory.is_relative_to(root),
            'raw compiler output identity')
    rows = {}
    total = 0
    for path in sorted(directory.rglob('*')):
        require(not path.is_symlink() and path.resolve() == path, 'raw compiler path drift')
        if path.is_file() and path.suffix == '.class':
            total += path.stat().st_size
            require(len(rows) < MAX_CLASSES and total <= MAX_CLASS_BYTES, 'raw compiler tree bound')
            rows[path.relative_to(directory).as_posix()] = path.read_bytes()
    manifest = {n: sha(v) for n, v in rows.items()}
    full_phase(phase, manifest, packed, label)
    jar = class_archive(rows)
    print('EXO_DECODER_RAW_REPLAY_ARCHIVE', label, len(rows), len(jar), sha(jar),
          'EXCLUDES_TARGET_FAMILY_IN_EXISTING_SOURCE_REPLAY', flush=True)
    return manifest, jar


def unchanged_siblings(proof, before, after, owners):
    old_targets = proof['family'](before, owners)
    new_targets = proof['family'](after, owners)
    all_equal('exo-decoder-unrelated-raw-siblings',
              {n: v for n, v in before.items() if n not in old_targets},
              {n: v for n, v in after.items() if n not in new_targets})


def replay(proof, label, config, sources, jar, owners, folder, env, step, logs, deadline, root, raw):
    actual = proof['source_replay'](label, config, sources, jar, owners, folder, env, step,
                                   logs, deadline, root, 'lib-exoplayer')
    equal(label + '-independent-to-raw', {n: sha(v) for n, v in actual.items()}, raw)
    return actual
