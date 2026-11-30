#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact raw Javac -> actual AGP typedef packaging -> AAR member proof."""
import hashlib
import json
from pathlib import Path

TYPEDEF = 'androidx/media3/exoplayer/text/TextRenderer$ReplacementState.class'
TYPEDEF_OWNER = 'androidx/media3/exoplayer/text/TextRenderer.class'


def require(ok, why):
    if not ok:
        raise RuntimeError('embedded package witness: ' + why)


def hashes(entries):
    return {n: hashlib.sha256(b).hexdigest() for n, b in entries.items()}


def delta(raw, packaged):
    return {'raw_only': sorted(set(raw)-set(packaged)),
            'packaged_only': sorted(set(packaged)-set(raw)),
            'changed': {n: {'raw_sha256': raw[n], 'packaged_sha256': packaged[n]}
                        for n in sorted(set(raw)&set(packaged)) if raw[n]!=packaged[n]}}


def report(label, raw, packaged):
    print('EMBEDDED_TRANSCRIPT_PACKAGING_DELTA',
          json.dumps({'label': label, **delta(raw, packaged)}, sort_keys=True), flush=True)


def prior_raw(root, aar, owners, proof):
    build = aar.parent.parent.parent
    require(aar.parent.name=='aar' and aar.parent.parent.name=='outputs'
            and build.is_relative_to(root), 'prior AAR output layout')
    directory = build/'intermediates/javac/release/compileReleaseJavaWithJavac/classes'
    require(directory.is_dir() and directory.resolve()==directory, 'prior Javac output absent')
    result = {}
    for owner in sorted(owners):
        p = directory/(owner+'.class')
        for q in sorted(p.parent.glob(p.stem+'*.class')):
            n = q.relative_to(directory).as_posix()
            if not proof['family']({n},{owner}):
                continue
            require(q.is_file() and q.resolve()==q, 'invalid prior Javac member '+n)
            result[n] = hashlib.sha256(q.read_bytes()).hexdigest()
    require({o+'.class' for o in owners}<=set(result), 'prior raw owner absent')
    return result


def capture(root, folder, owners):
    # Observe the actual compiler and AAR packaging task, and independently
    # invoke its own installed typedef transformer on the captured raw bytes.
    # No production inputs, flags, output or Gradle dependency are rewritten.
    config = json.dumps({'root':str(root), 'folder':str(folder),
                         'owners':{n:sorted(v) for n,v in owners.items()}},sort_keys=True)
    script = folder/'embedded-package-witness.gradle'
    script.write_text("""
import groovy.json.JsonOutput
import groovy.json.JsonSlurper
import java.security.MessageDigest
import java.util.zip.ZipFile

def config = new JsonSlurper().parseText('''%s''')
def hash = { byte[] bytes -> MessageDigest.getInstance('SHA-256').digest(bytes).encodeHex().toString() }
def hashFile = { File f -> hash(f.bytes) }
def ensure = { ok, why -> if (!ok) throw new GradleException('embedded package witness: ' + why) }
def family = { String n, List owners ->
    owners.any { o -> n == o + '.class' || (n.startsWith(o + '$') && n.endsWith('.class')) }
}
def scan = { File dir, List owners ->
    ensure(dir.isDirectory() && dir.absoluteFile == dir.canonicalFile, 'raw Javac destination identity')
    def result = [:]
    owners.each { owner ->
        def p = new File(dir, owner + '.class')
        ensure(p.isFile(), 'raw owner absent: ' + owner)
        p.parentFile.listFiles().sort { it.name }.each { f ->
            String n = dir.toPath().relativize(f.toPath()).toString()
            if (family(n, [owner])) {
                ensure(f.isFile() && f.absoluteFile == f.canonicalFile && !result.containsKey(n),
                    'invalid raw class: ' + n)
                result[n] = hashFile(f)
            }
        }
    }
    result
}
gradle.projectsEvaluated {
    def root = gradle.rootProject
    if (root.projectDir.canonicalPath != config.root) return
    config.owners.each { String name, List owners ->
        def project = root.project(':' + name)
        def compile = project.tasks.named('compileReleaseJavaWithJavac').get()
        def sync = project.tasks.named('syncReleaseLibJars').get()
        def extract = project.tasks.named('extractReleaseAnnotations').get()
        def rawDir = { compile.destinationDirectory.get().asFile.canonicalFile }
        def raw = null
        def before = null
        compile.doLast {
            raw = scan(rawDir(), owners)
            println('EMBEDDED_TRANSCRIPT_ACTUAL_JAVAC_OUTPUT ' + JsonOutput.toJson(
                [module:name, task:compile.path, path:rawDir().path, classes:raw]))
        }
        sync.doFirst {
            ensure(raw != null && raw == scan(rawDir(), owners),
                'compiler output changed before sync: ' + name)
            def inputs = sync.inputs.files.files.collect { it.canonicalFile }
            ensure(raw.keySet().every { n -> inputs.contains(rawDir()) ||
                inputs.contains(new File(rawDir(), n).canonicalFile) },
                'actual sync does not consume captured Javac directory: ' + name)
            // AOSP LibraryAarJarsTask public getters; resolve on the actual
            // installed task. A different API/model stops rather than fakes
            // a recipe or substitutes a packager.
            def recipeProperty = sync.class.getMethod('getTypedefRecipe').invoke(sync)
            def recipe = recipeProperty.isPresent() ? recipeProperty.get().asFile.canonicalFile : null
            def main = sync.class.getMethod('getMainClassLocation').invoke(sync).get().asFile.canonicalFile
            def build = project.layout.buildDirectory.get().asFile.canonicalFile.toPath()
            ensure(main.name == 'classes.jar' && main.toPath().startsWith(build) &&
                sync.outputs.files.files.any { f -> f.canonicalFile == main ||
                    (f.isDirectory() && main.toPath().startsWith(f.canonicalFile.toPath())) },
                'actual sync main jar output identity: ' + name)
            def transformer = null
            def filter = null
            def tool = null
            def recipeLines = []
            if (recipe != null) {
                ensure(recipe.isFile() && recipe.length() <= 4*1024*1024 &&
                    recipe.toPath().startsWith(build) && inputs.contains(recipe) &&
                    extract.outputs.files.files.any { f -> f.canonicalFile == recipe ||
                        (f.isDirectory() && recipe.toPath().startsWith(f.canonicalFile.toPath())) },
                    'actual extract/sync typedef recipe identity: ' + name)
                def type = sync.class.classLoader.loadClass('com.android.tools.lint.typedefs.TypedefRemover')
                def constructor = type.constructors.find { it.parameterTypes.toList() == [File] }
                if (constructor != null) {
                    transformer = constructor.newInstance(recipe)
                } else {
                    transformer = type.getConstructor().newInstance()
                    type.getMethod('setTypedefFile', File).invoke(transformer, recipe)
                }
                filter = type.getMethod('filter', String, InputStream)
                def location = new File(type.protectionDomain.codeSource.location.toURI()).canonicalFile
                ensure(location.isFile() && location.name.endsWith('.jar'), 'actual AGP transformer code source')
                tool = [className:type.name, jar:location.name, sha256:hashFile(location),
                        method:filter.toGenericString()]
                recipeLines = recipe.readLines('UTF-8').findAll { it.contains('TextRenderer$ReplacementState') }
                ensure(recipeLines.size() <= 4, 'unexpected typedef recipe target multiplicity')
            }
            def transformed = [:]
            raw.keySet().sort().each { String member ->
                byte[] bytes = new File(rawDir(), member).bytes
                ensure(hash(bytes) == raw[member], 'raw member changed: ' + member)
                if (transformer == null) {
                    transformed[member] = hash(bytes)
                } else {
                    def original = new ByteArrayInputStream(bytes)
                    def out = filter.invoke(transformer, member, original)
                    try {
                        if (out != null) transformed[member] = hash(out.bytes)
                    } finally {
                        if (out != null) out.close()
                        original.close()
                    }
                }
            }
            before = [module:name, compilerTask:compile.path, annotationTask:extract.path,
                syncTask:sync.path, rawPath:rawDir().path, raw:raw, transformed:transformed,
                recipe:recipe == null ? null : [path:recipe.path, sha256:hashFile(recipe), targetLines:recipeLines],
                transformer:tool, mainJar:main.path]
            println('EMBEDDED_TRANSCRIPT_ACTUAL_PACKAGE_INPUT ' + JsonOutput.toJson(before))
        }
        sync.doLast {
            ensure(before != null && before.raw == scan(rawDir(), owners),
                'compiler input changed during sync: ' + name)
            if (before.recipe != null) {
                ensure(hashFile(new File(before.recipe.path)) == before.recipe.sha256,
                    'typedef recipe changed during sync: ' + name)
            }
            def main = new File(before.mainJar)
            ensure(main.isFile() && main.absoluteFile == main.canonicalFile, 'actual sync jar absent')
            def packaged = [:]
            new ZipFile(main).withCloseable { zip ->
                zip.entries().each { entry ->
                    if (family(entry.name, owners)) {
                        ensure(!packaged.containsKey(entry.name), 'duplicate sync jar member')
                        zip.getInputStream(entry).withCloseable { input ->
                            packaged[entry.name] = hash(input.bytes)
                        }
                    }
                }
            }
            def record = before + [packaged:packaged, mainJarSha256:hashFile(main)]
            def result = new File(config.folder, name + '-packaging.json')
            ensure(!result.exists(), 'duplicate packaging evidence')
            result.setText(JsonOutput.toJson(record), 'UTF-8')
            println('EMBEDDED_TRANSCRIPT_ACTUAL_PACKAGE_OUTPUT ' + JsonOutput.toJson(record))
            ensure(packaged == before.transformed, 'actual sync jar differs from same-plugin typedef replay: ' + name)
        }
    }
}
""" % config,encoding='utf-8')
    return script


def contract(module, raw, transformed, packaged, recipe, transformer):
    diff=delta(raw,packaged)
    require(transformed==packaged,'actual AGP typedef replay differs from package '+module)
    if not diff['raw_only'] and not diff['packaged_only'] and not diff['changed']:
        return
    require(module=='lib-exoplayer' and diff['raw_only']==[TYPEDEF]
            and not diff['packaged_only'] and set(diff['changed'])<={TYPEDEF_OWNER},
            'unreviewed compile-to-package member delta '+module)
    name=TYPEDEF.removesuffix('.class')
    require(recipe is not None and transformer is not None and
            transformer['className']=='com.android.tools.lint.typedefs.TypedefRemover' and
            any(name in line.split() or TYPEDEF in line.split() for line in recipe['targetLines']),
            'fixed SOURCE IntDef not proved by actual typedef recipe '+module)


def selftest():
    raw={TYPEDEF_OWNER:'raw',TYPEDEF:'annotation','other.class':'keep'}
    packed={TYPEDEF_OWNER:'stripped','other.class':'keep'}
    recipe={'targetLines':['D '+TYPEDEF.removesuffix('.class')]}
    tool={'className':'com.android.tools.lint.typedefs.TypedefRemover'}
    contract('lib-exoplayer',raw,packed,packed,recipe,tool)
    contract('lib-common',{'owner.class':'same'},{'owner.class':'same'},
             {'owner.class':'same'},None,None)
    cases=[
        ('lib-common',raw,packed,packed,recipe,tool),
        ('lib-exoplayer',raw,packed,dict(packed,**{'other.class':'changed'}),recipe,tool),
        ('lib-exoplayer',raw,{}, {},recipe,tool),
        ('lib-exoplayer',raw,packed,packed,{'targetLines':['D other.class']},tool),
        ('lib-exoplayer',raw,packed,packed,recipe,None),
    ]
    for args in cases:
        try:
            contract(*args)
        except RuntimeError:
            continue
        raise RuntimeError('embedded package witness: negative control accepted')
    print('PASS_EMBEDDED_TRANSCRIPT_PACKAGE_CONTRACT_SELFTEST',2,len(cases),flush=True)


def verify(folder,module,owners,archive,replay,proof):
    p=folder/(module+'-packaging.json')
    require(p.is_file() and p.resolve()==p and p.stat().st_size<512*1024,
            'actual sync package evidence absent')
    r=json.loads(p.read_text(encoding='utf-8'))
    require(r['module']==module and r['compilerTask']==':'+module+':compileReleaseJavaWithJavac'
            and r['annotationTask']==':'+module+':extractReleaseAnnotations'
            and r['syncTask']==':'+module+':syncReleaseLibJars','actual task identity')
    require(r['raw']==hashes(replay),'independent Javac / actual raw class bytes differ '+module)
    entries=proof['class_bytes'](archive[0])
    packaged={n:entries[n] for n in proof['family'](entries,owners)}
    actual=hashes(packaged)
    require(r['mainJarSha256']==hashlib.sha256(archive[0]).hexdigest()
            and r['packaged']==actual,'actual sync classes.jar / AAR class bytes differ '+module)
    report(module,r['raw'],actual)
    contract(module,r['raw'],r['transformed'],actual,r['recipe'],r['transformer'])
    print('PASS_EMBEDDED_TRANSCRIPT_REAL_JAVAC_TO_AGP_TO_AAR',module,len(r['raw']),len(actual),flush=True)
    return packaged,r['raw']


if __name__ == '__main__':
    selftest()
