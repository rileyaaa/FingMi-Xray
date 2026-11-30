#!/usr/bin/env python3
"""Same-stage raw Javac and actual AGP typedef packaging proof, only for Exo decoder."""
import hashlib
import json
from pathlib import Path
import runpy

EXO = 'androidx/media3/exoplayer/'
TYPEDEFS = {EXO + 'mediacodec/MediaCodecRenderer$' + n + '.class' for n in (
    'ReconfigurationState', 'DrainState', 'DrainAction', 'AdaptationWorkaroundMode')}
OUTER = EXO + 'mediacodec/MediaCodecRenderer.class'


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
        def rows = new TreeMap()
        owners.each { owner ->
            File main = new File(dir, owner + '.class')
            main.parentFile.listFiles()?.each { f ->
                def name = dir.toPath().relativize(f.toPath()).toString()
                if (belongs(name)) {
                    if (!f.isFile() || f.absoluteFile != f.canonicalFile)
                        throw new GradleException('unexpected raw class path')
                    rows[name] = f.bytes
                }
            }
        }
        if (rows.isEmpty() || rows.size() > 256) throw new GradleException('raw family bound')
        rows
    }
    def hashes = { rows -> rows.collectEntries { n,b -> [(n):hash(b)] } }
    def result = [:]
    def write = {
        new File(%s).setText(JsonOutput.toJson(result), 'UTF-8')
        println('EXO_DECODER_AGP_PHASE ' + JsonOutput.toJson(result))
    }
    javac.doLast {
        result.javac = hashes(raw())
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
        result.packInput = hashes(rows)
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
        result.transformed = transformed
        write()
    }
    pack.doLast {
        def rows = new TreeMap()
        File jar = pack.mainClassLocation.get().asFile
        if (!pack.outputs.files.files.any { it.canonicalFile == jar.canonicalFile })
            throw new GradleException('classes.jar is not the actual packaging task output')
        new ZipFile(jar).withCloseable { z ->
            z.entries().each { entry ->
                if (belongs(entry.name)) {
                    if (rows.containsKey(entry.name)) throw new GradleException('duplicate packed class')
                    rows[entry.name] = z.getInputStream(entry).withCloseable { hash(it.bytes) }
                }
            }
        }
        result.packOutput = rows
        result.packInputAfter = hashes(raw())
        write()
    }
}
""" % (json.dumps(str(root)), json.dumps(sorted(owners)), json.dumps(str(trace))), encoding='utf-8')
    return script, inputs, phase, trace


def validate(trace, raw, packed):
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
    # Only known source-retention typedefs and their enclosing class can
    # differ. The exact transformed bytes must already equal the real AAR.
    # This is a stage identity proof, not an omission from AAR comparison.
    require(not added and removed <= TYPEDEFS and changed <= {OUTER}
            and bool(removed) == bool(changed), 'unreviewed packaging delta')
    declared = {row[2:] + '.class' for row in result['recipe'] if row.startswith('D ')}
    require(declared & set(raw) == removed, 'actual typedef recipe removal differs from raw/packed delta')
    require(TYPEDEFS <= set(raw), 'fixed private typedef compiler family missing')
    print('PASS_EXO_DECODER_EXACT_PACKAGING_STAGE', len(raw), len(packed), sorted(removed),
          sorted(changed), flush=True)
    return result


def replay(proof, label, config, sources, jar, owners, folder, env, step, logs, deadline, root, raw):
    actual = proof['source_replay'](label, config, sources, jar, owners, folder, env, step,
                                   logs, deadline, root, 'lib-exoplayer')
    equal(label + '-independent-to-raw', {n: sha(v) for n, v in actual.items()}, raw)
    return actual
