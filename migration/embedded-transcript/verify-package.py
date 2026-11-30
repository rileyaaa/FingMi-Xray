#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact raw Javac -> actual AGP typedef packaging -> AAR member proof."""
import hashlib
import json
import struct
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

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


def capture(root, folder, owners, aars):
    # Observe the actual compiler and AAR packaging task, and independently
    # invoke its own installed typedef transformer on the captured raw bytes.
    # No production inputs, flags, output or Gradle dependency are rewritten.
    config = json.dumps({'root':str(root), 'folder':str(folder),
                         'owners':{n:sorted(v) for n,v in owners.items()},
                         'aars':{n:str(aars[n]) for n in owners}},sort_keys=True)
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
        def bundle = project.tasks.named('bundleReleaseAar').get()
        def aar = new File(config.aars[name])
        def buildRoot = project.layout.buildDirectory.get().asFile.canonicalFile.toPath()
        ensure(aar.absoluteFile == aar.canonicalFile && aar.name == name + '-release.aar' &&
            aar.toPath().startsWith(buildRoot), 'actual bundle AAR path identity: ' + name)
        def stages = Collections.synchronizedList([])
        def aarStage = { String phase ->
            ensure(!aar.exists() || (aar.isFile() && aar.absoluteFile == aar.canonicalFile),
                'invalid AAR observation path: ' + name)
            def present = aar.isFile()
            stages.add([stage:phase, present:present, bytes:present ? aar.length() : null,
                        sha256:present ? hashFile(aar) : null])
        }
        aarStage('configured')
        compile.doFirst { aarStage('javac-before') }
        extract.doLast { aarStage('extract-after') }
        def rawDir = { compile.destinationDirectory.get().asFile.canonicalFile }
        def raw = null
        def before = null
        compile.doLast {
            aarStage('javac-after')
            raw = scan(rawDir(), owners)
            println('EMBEDDED_TRANSCRIPT_ACTUAL_JAVAC_OUTPUT ' + JsonOutput.toJson(
                [module:name, task:compile.path, path:rawDir().path, classes:raw]))
        }
        sync.doFirst {
            aarStage('sync-before')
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
            aarStage('sync-after')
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
        bundle.doFirst {
            ensure(bundle.outputs.files.files.any { f -> f.canonicalFile == aar ||
                aar.toPath().startsWith(f.canonicalFile.toPath()) },
                'expected AAR is not declared bundle output: ' + name)
            aarStage('bundle-before')
        }
        bundle.doLast {
            aarStage('bundle-after')
            ensure(aar.isFile(), 'actual bundle output absent: ' + name)
            def result = new File(config.folder, name + '-bundle.json')
            ensure(!result.exists(), 'duplicate bundle evidence')
            result.setText(JsonOutput.toJson([module:name, task:bundle.path,
                output:root.projectDir.canonicalFile.toPath().relativize(aar.toPath()).toString(),
                stages:stages]), 'UTF-8')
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



def file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fixed_reference(frozen, output, expected):
    require(frozen.is_file() and frozen.resolve()==frozen and not frozen.is_symlink()
            and output.is_file() and output.resolve()==output and not output.is_symlink()
            and not frozen.samefile(output) and frozen.stat().st_nlink==1
            and 0<frozen.stat().st_size<=128*1024*1024
            and 0<output.stat().st_size<=128*1024*1024
            and file_sha(frozen)==expected, 'original AAR reference identity')


def member_diff(left, right):
    names=sorted(n for n in set(left)|set(right) if left.get(n)!=right.get(n))
    return {'count':len(names),'examples':{n:{'before':left.get(n),'after':right.get(n)}
                                          for n in names[:16]}}


def zip_view(source):
    # Read central and local member metadata, including compressed bytes.
    # All uncompressed members are separately checked by the existing archive
    # verifier. Never normalize, rewrite or repack the immutable reference.
    with (source.open('rb') if isinstance(source,Path) else BytesIO(source)) as stream:
        with ZipFile(stream) as z:
            infos=z.infolist()
            names=[i.filename for i in infos]
            require(len(names)==len(set(names)) and 0<len(names)<=20000
                    and sum(i.file_size for i in infos)<=512*1024*1024,
                    'ZIP inventory bound/duplicate')
            stable,layout={},{}
            def read_exact(n):
                data=stream.read(n)
                require(len(data)==n,'truncated ZIP member')
                return data
            def digest(data): return hashlib.sha256(data).hexdigest()
            for i in infos:
                n=i.filename
                require(0<len(n)<=512 and '\\' not in n and
                        all(p not in ('','.','..') for p in n.rstrip('/').split('/'))
                        and not any(ord(c)<32 or ord(c)==127 for c in n)
                        and not i.flag_bits&1, 'invalid ZIP member name/type')
                stream.seek(i.header_offset)
                sig,ver,flags,method,tm,dt,crc,cs,us,nlen,xlen=struct.unpack(
                    '<4s5H3I2H',read_exact(30))
                require(sig==b'PK\x03\x04' and method==i.compress_type
                        and flags==i.flag_bits,'local ZIP header identity')
                local_name=read_exact(nlen)
                local_extra=read_exact(xlen)
                compressed=read_exact(i.compress_size)
                stable[n]={'method':i.compress_type,'flags':i.flag_bits,
                           'create_system':i.create_system,'create_version':i.create_version,
                           'extract_version':i.extract_version,'volume':i.volume,
                           'internal_attr':i.internal_attr,'external_attr':i.external_attr,
                           'reserved':i.reserved,'extra_sha256':digest(i.extra),
                           'comment_sha256':digest(i.comment),'local_version':ver,
                           'local_name_sha256':digest(local_name),
                           'local_extra_sha256':digest(local_extra)}
                layout[n]={'date_time':list(i.date_time),'header_offset':i.header_offset,
                           'compressed_size':i.compress_size,'file_size':i.file_size,'crc':i.CRC,
                           'local_time':tm,'local_date':dt,'local_crc':crc,
                           'local_compressed_size':cs,'local_file_size':us,
                           'compressed_sha256':digest(compressed)}
            return {'order':names,'comment_sha256':digest(z.comment),
                    'stable':stable,'layout':layout}


def zip_delta(left, right):
    stable=member_diff(left['stable'],right['stable'])
    layout=member_diff(left['layout'],right['layout'])
    order=left['order']!=right['order']
    comment=left['comment_sha256']!=right['comment_sha256']
    fields={}
    for n in set(left['layout'])&set(right['layout']):
        for k,v in left['layout'][n].items():
            if v!=right['layout'][n][k]: fields[k]=fields.get(k,0)+1
    return {'stable_delta':stable,'layout_delta':layout,'layout_fields':fields,
            'order_changed':order,'archive_comment_changed':comment,
            'stable_equal':not stable['count'] and not comment,
            'representation_changed':bool(layout['count'] or order)}


def zip_record_witness(source):
    """Account for classic single-disk ZIP records not covered by member hashes.

    The existing size/member bounds do not require ZIP64. Do not infer an
    equivalence for an unreviewed record format: the caller may still accept
    the original exact container bytes, never a different unsupported ZIP.
    """
    with (source.open('rb') if isinstance(source,Path) else BytesIO(source)) as stream:
        with ZipFile(stream) as z:
            infos=z.infolist()
            require(0<len(infos)<=20000 and len({i.filename for i in infos})==len(infos),
                    'ZIP record inventory')
            stream.seek(0,2)
            end=stream.tell()
            def read_at(offset,size):
                require(0<=offset<=end and 0<=size<=end-offset, 'ZIP record range')
                stream.seek(offset)
                data=stream.read(size)
                require(len(data)==size,'ZIP record truncated')
                return data
            def region(start,stop):
                require(0<=start<=stop<=end,'ZIP opaque record range')
                stream.seek(start)
                digest=hashlib.sha256()
                remaining=stop-start
                while remaining:
                    data=stream.read(min(remaining,65536))
                    require(data,'ZIP opaque record truncated')
                    digest.update(data)
                    remaining-=len(data)
                return {'bytes':stop-start,'sha256':digest.hexdigest()}
            # Require the real EOCD at EOF, not a permissive reader's last
            # recognizable signature followed by unaccounted trailer bytes.
            eocd=end-22-len(z.comment)
            sig,disk,c_disk,count,total,csize,coffset,clen=struct.unpack(
                '<4s4H2IH',read_at(eocd,22))
            require(sig==b'PK\x05\x06' and disk==c_disk==0 and count==total==len(infos)
                    and csize!=0xffffffff and coffset!=0xffffffff and clen==len(z.comment)
                    and read_at(eocd+22,clen)==z.comment,'unreviewed ZIP EOCD/ZIP64/trailer')
            central=eocd-csize
            base=central-coffset
            require(0<=base<=central and central==z.start_dir,'ZIP central directory placement')
            stable={}
            # Read each central record's raw fixed metadata and variable fields.
            # Only the already-accounted DOS time, CRC/sizes and offset may vary.
            pos=central
            central_names={}
            for i in infos:
                n=i.filename
                head=read_at(pos,46)
                sig,made,needed,flags,method,tm,dt,crc,cs,us,nlen,xlen,mlen,diskno,ia,ea,offset=struct.unpack(
                    '<4s6H3I5H2I',head)
                stop=pos+46+nlen+xlen+mlen
                require(sig==b'PK\x01\x02' and diskno==0 and stop<=eocd
                        and flags==i.flag_bits and method==i.compress_type
                        and (crc,cs,us)==(i.CRC,i.compress_size,i.file_size)
                        and base+offset==i.header_offset and offset!=0xffffffff,
                        'ZIP central record identity '+n)
                raw_name=read_at(pos+46,nlen)
                require(read_at(pos+46+nlen,xlen)==i.extra
                        and read_at(pos+46+nlen+xlen,mlen)==i.comment,
                        'ZIP central extra/comment identity '+n)
                central_names[n]=raw_name
                stable[n]={'central_fixed_sha256':hashlib.sha256(head[:12]+head[28:42]).hexdigest(),
                           'central_name_sha256':hashlib.sha256(raw_name).hexdigest()}
                pos=stop
            stable['/central-tail']=region(pos,eocd)
            ordered=sorted(infos,key=lambda i:i.header_offset)
            stable['/prefix']=region(0,ordered[0].header_offset)
            for index,i in enumerate(ordered):
                n=i.filename
                start=i.header_offset
                stop=ordered[index+1].header_offset if index+1<len(ordered) else central
                head=read_at(start,30)
                sig,ver,flags,method,tm,dt,crc,cs,us,nlen,xlen=struct.unpack('<4s5H3I2H',head)
                data_start=start+30+nlen+xlen
                data_end=data_start+i.compress_size
                require(sig==b'PK\x03\x04' and flags==i.flag_bits and method==i.compress_type
                        and start>=base and data_start<=data_end<=stop<=central
                        and read_at(start+30,nlen)==central_names[n], 'ZIP local record identity '+n)
                require(cs!=0xffffffff and us!=0xffffffff,'unreviewed local ZIP64 '+n)
                descriptor='none'
                if flags&8:
                    require(crc in (0,i.CRC) and cs in (0,i.compress_size)
                            and us in (0,i.file_size),'ZIP local descriptor placeholders '+n)
                    value=struct.pack('<III',i.CRC,i.compress_size,i.file_size)
                    options=[('unsigned32',value),('signed32',b'PK\x07\x08'+value)]
                    matched=[(kind,len(raw)) for kind,raw in options
                             if len(raw)<=stop-data_end and read_at(data_end,len(raw))==raw]
                    require(len(matched)==1,'ZIP data descriptor identity '+n)
                    descriptor,advance=matched[0]
                    data_end+=advance
                else:
                    require((crc,cs,us)==(i.CRC,i.compress_size,i.file_size),
                            'ZIP local CRC/size identity '+n)
                # No opaque bytes are silently treated as timestamp/order or
                # compression drift. Preserve all padding/gaps exactly.
                stable[n].update(descriptor=descriptor,opaque_gap=region(data_end,stop))
            return stable


def zip_record_delta(left,right,identical):
    if identical:
        return {'identical':True,'ok':True,'unreviewed_delta':{'count':0,'examples':{}}}
    try:
        before=zip_record_witness(left)
        after=zip_record_witness(right)
    except (RuntimeError,ValueError,struct.error,OverflowError) as failure:
        return {'identical':False,'ok':False,'unreviewed_record':str(failure)[:512]}
    change=member_diff(before,after)
    return {'identical':False,'ok':not change['count'],'unreviewed_delta':change}


def compare_rebuild(module, frozen, output, expected, ops):
    fixed_reference(frozen,output,expected)
    before,after=ops['archive'](frozen),ops['archive'](output)
    domains={n:member_diff(a,b) for n,a,b in zip(
        ('class','jar_nonclass','aar_payload'),before[1],after[1])}
    outer=zip_delta(zip_view(frozen),zip_view(output))
    inner=zip_delta(zip_view(before[0]),zip_view(after[0]))
    actual=file_sha(output)
    old_jar=hashlib.sha256(before[0]).hexdigest()
    new_jar=hashlib.sha256(after[0]).hexdigest()
    payload_equal=before[1]==after[1]
    outer['record_coverage']=zip_record_delta(frozen,output,actual==expected)
    inner['record_coverage']=zip_record_delta(before[0],after[0],old_jar==new_jar)
    # A rebuilt ZIP is a separate witness, not a replacement expected SHA.
    # The only permitted nonidentity is a demonstrated container layout or
    # compressed representation change with every decoded member identical
    # and all non-layout metadata (including comments/extra) unchanged.
    acceptable=(payload_equal and outer['stable_equal'] and inner['stable_equal']
                and outer['record_coverage']['ok'] and inner['record_coverage']['ok']
                and (actual==expected or outer['representation_changed'])
                and (old_jar==new_jar or inner['representation_changed']))
    classification=('BYTE_IDENTICAL' if acceptable and actual==expected else
                    'ZIP_REPRESENTATION_ONLY' if acceptable else
                    'MEMBER_OR_UNREVIEWED_CONTAINER_DRIFT')
    print('EMBEDDED_TRANSCRIPT_PRIOR_REBUILD_COMPARISON',json.dumps({
        'module':module,'prior_sha256':expected,'rebuilt_sha256':actual,
        'prior_classes_jar_sha256':old_jar,'rebuilt_classes_jar_sha256':new_jar,
        'member_delta':domains,'outer_zip':outer,'classes_jar_zip':inner,
        'classification':classification},sort_keys=True),flush=True)
    require(file_sha(frozen)==expected,'immutable original AAR changed during comparison')
    if acceptable:
        # Reuse the existing complete class, nonclass and native payload gate.
        ops['delta'](before[1],after[1],set(),set())
    return after,acceptable


def rebuild_selftest(ops):
    import tempfile
    from zipfile import ZIP_DEFLATED
    def zip_bytes(rows,year=2024,comment=b'',attrs=0o100644<<16):
        stream=BytesIO()
        with ZipFile(stream,'w') as z:
            z.comment=comment
            for n,b in rows:
                info=ZipInfo(n,date_time=(year,1,1,0,0,0))
                info.compress_type=ZIP_DEFLATED
                info.create_system=3
                info.external_attr=attrs
                z.writestr(info,b)
        return stream.getvalue()
    def aar(jar,year=2024,native=b'native',manifest=b'manifest',extra=(),reverse=False,attrs=0o100644<<16):
        rows=[('classes.jar',jar),('AndroidManifest.xml',manifest),
              ('jni/arm64-v8a/libfixture.so',native),*extra]
        return zip_bytes(list(reversed(rows)) if reverse else rows,year,attrs=attrs)
    rows=[('fixture/Owner.class',b'class'),('META-INF/MANIFEST.MF',b'jar-metadata')]
    jar=zip_bytes(rows)
    original=aar(jar)
    positive=[original,aar(jar,2025,reverse=True),
              aar(zip_bytes(list(reversed(rows)),2025),2025,reverse=True)]
    negative=[aar(zip_bytes([('fixture/Owner.class',b'changed'),rows[1]])),
              aar(zip_bytes([rows[0],('META-INF/MANIFEST.MF',b'changed')])),
              aar(jar,native=b'changed'),aar(jar,manifest=b'changed'),
              aar(jar,extra=(('extra.txt',b'new'),)),
              aar(zip_bytes(rows+[('fixture/Extra.class',b'new')])),
              aar(zip_bytes(rows,comment=b'changed')),aar(jar,attrs=0o100755<<16)]
    with tempfile.TemporaryDirectory(prefix='embedded-zip-rebuild-') as temp:
        folder=Path(temp).resolve()
        frozen,output=folder/'original.aar',folder/'output.aar'
        frozen.write_bytes(original)
        expected=file_sha(frozen)
        import contextlib
        import io
        # Keep the real-run comparison output bounded; local fixture verdicts
        # are summarized, never confused with actual runner artifacts.
        for raw,ok in [(b,True) for b in positive]+[(b,False) for b in negative]:
            output.write_bytes(raw)
            with contextlib.redirect_stdout(io.StringIO()):
                _,observed=compare_rebuild('synthetic-fixture',frozen,output,expected,ops)
            require(observed==ok,'ZIP rebuild fixture verdict')
            require(frozen.read_bytes()==original,'fixture original changed')
        for left,right,digest in ((frozen,frozen,expected),(frozen,output,'0'*64)):
            try: fixed_reference(left,right,digest)
            except RuntimeError: continue
            raise RuntimeError('embedded package witness: reference negative control accepted')
    print('PASS_EMBEDDED_TRANSCRIPT_IMMUTABLE_REBUILD_SELFTEST',len(positive),len(negative)+2,flush=True)
    record_selftest(ops)


def record_selftest(ops):
    import contextlib
    import io
    import tempfile
    from zipfile import ZIP_DEFLATED
    class Stream:
        # A real unseekable ZIP writer produces bit-3 data descriptors.
        def __init__(self): self.buffer=BytesIO()
        def write(self,data): return self.buffer.write(data)
        def flush(self): pass
    def pack(rows,year=2024,streaming=False):
        out=Stream() if streaming else BytesIO()
        with ZipFile(out,'w') as z:
            for n,raw in rows:
                info=ZipInfo(n,date_time=(year,1,1,0,0,0))
                info.compress_type=ZIP_DEFLATED
                info.create_system=3
                info.external_attr=0o100644<<16
                z.writestr(info,raw)
        return (out.buffer if streaming else out).getvalue()
    def crc_change(raw,descriptor):
        with ZipFile(BytesIO(raw)) as z:
            i=z.getinfo('AndroidManifest.xml')
            require(bool(i.flag_bits&8)==descriptor,'fixture descriptor form')
        offset=i.header_offset+14
        if descriptor:
            *_,nlen,xlen=struct.unpack_from('<4s5H3I2H',raw,i.header_offset)
            offset=i.header_offset+30+nlen+xlen+i.compress_size
            require(raw[offset:offset+4]==b'PK\x07\x08','fixture signed descriptor')
            offset+=4
        changed=bytearray(raw)
        struct.pack_into('<I',changed,offset,i.CRC^1)
        return bytes(changed)
    jar=pack([('fixture/Owner.class',b'class')])
    rows=[('classes.jar',jar),('AndroidManifest.xml',b'manifest'),
          ('jni/arm64-v8a/libfixture.so',b'native')]
    original=pack(rows)
    streamed=pack(rows,streaming=True)
    changed=pack(rows,2025)
    changed_stream=pack(list(reversed(rows)),2025,True)
    cases=[(original,original,True),
           (original,changed,True),
           (streamed,changed_stream,True),
           (original,crc_change(original,False),False),
           (original,b'unreviewed-fixture'+original,False),
           (original,changed+b'unreviewed-fixture',False),
           (streamed,crc_change(changed_stream,True),False),
           (original,pack([('classes.jar',b'unreviewed-fixture'+jar),*rows[1:]],2025),False)]
    with tempfile.TemporaryDirectory(prefix='embedded-zip-record-') as temp:
        folder=Path(temp).resolve()
        frozen,output=folder/'original.aar',folder/'output.aar'
        for before,after,expected in cases:
            frozen.write_bytes(before)
            output.write_bytes(after)
            sha=file_sha(frozen)
            with contextlib.redirect_stdout(io.StringIO()):
                _,accepted=compare_rebuild('synthetic-record-fixture',frozen,output,sha,ops)
            require(accepted==expected and file_sha(frozen)==sha,'ZIP record witness fixture verdict')
    print('PASS_EMBEDDED_TRANSCRIPT_ZIP_RECORD_SELFTEST',3,5,flush=True)


def verify_bundle(folder,module,root,output,initial_sha):
    p=folder/(module+'-bundle.json')
    require(p.is_file() and p.resolve()==p and p.stat().st_size<32768,
            'actual bundle stage evidence absent '+module)
    r=json.loads(p.read_text(encoding='utf-8'))
    require(r['module']==module and r['task']==':'+module+':bundleReleaseAar'
            and r['output']==output.relative_to(root).as_posix(),'actual bundle output identity '+module)
    print('EMBEDDED_TRANSCRIPT_AAR_STAGE_IDENTITY',json.dumps(r,sort_keys=True),flush=True)
    rows=r['stages']
    by_stage={v['stage']:v for v in rows}
    unchanged={'configured','javac-before','javac-after','extract-after','sync-before','sync-after'}
    require(len(rows)==len(by_stage)==8 and set(by_stage)==unchanged|{'bundle-before','bundle-after'},
            'actual bundle observation stage closure '+module)
    require(rows[0]['stage']=='configured' and rows[-2]['stage']=='bundle-before'
            and rows[-1]['stage']=='bundle-after','actual bundle observation order '+module)
    require(all(by_stage[k]['present'] and by_stage[k]['sha256']==initial_sha for k in unchanged),
            'AAR changed before actual bundle writer '+module)
    prior=by_stage['bundle-before']
    require((prior['present'] and prior['sha256']==initial_sha)
            or (not prior['present'] and prior['sha256'] is None and prior['bytes'] is None),
            'unreviewed pre-bundle AAR change '+module)
    final=by_stage['bundle-after']
    require(final['present'] and final['sha256']==file_sha(output)
            and final['bytes']==output.stat().st_size,'actual bundle output changed after task '+module)


if __name__ == '__main__':
    selftest()
