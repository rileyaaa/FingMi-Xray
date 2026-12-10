package com.fongmi.gradle

import groovy.json.JsonSlurper
import org.gradle.api.GradleException

import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.ZipFile

/** Producer-side 593 native input lock. Does not authenticate or create an APK. */
final class MpvSidecarHandoff {
    // Public NDK API-24 platform libraries for both ARM targets; do not use a
    // private platform SONAME or a newer SDK as a substitute for a host payload.
    private static final Set<String> SYSTEM = [
            'libEGL.so', 'libGLESv1_CM.so', 'libGLESv2.so', 'libGLESv3.so',
            'libOpenMAXAL.so', 'libOpenSLES.so', 'libandroid.so', 'libc.so',
            'libcamera2ndk.so', 'libdl.so', 'libjnigraphics.so', 'liblog.so',
            'libm.so', 'libmediandk.so', 'libvulkan.so', 'libz.so'
    ].toSet().asImmutable()
    private static final Set<String> NOT_IN_HOST = (AbiApkPackaging.MPV_LIBRARIES +
            AbiApkPackaging.THUNDER_LIBRARIES + [AbiApkPackaging.RUNTIME_PROFILES.nodejs.library,
            AbiApkPackaging.RUNTIME_PROFILES.quickjs.library]).toSet().asImmutable()
    private static final Set<String> SPLIT_FFMPEG = ['libavcodec.so', 'libavdevice.so',
            'libavfilter.so', 'libavformat.so', 'libavutil.so', 'libswresample.so', 'libswscale.so'].toSet().asImmutable()
    private static final String CXX = 'libc++_shared.so'
    private static final String FFMPEG = 'libffmpeg.so'
    private static final long MAX_LIBRARY = 128L * 1024 * 1024
    private static final int MAX_LINKED_LIBRARIES = 32

    static Map<String, Object> inspect(File receipt, String approvedSha, Collection<File> inputs, String abi) {
        if (!AbiApkPackaging.ABI_FLAVORS.containsValue(abi)) throw blocked('unexpected ABI')
        def locked = approvedArchives(receipt, approvedSha, inputs)
        def relevant = nativeEntries(locked, abi)
        def pending = new ArrayDeque<String>(AbiApkPackaging.MPV_LIBRARIES + [CXX, FFMPEG])
        def host = new TreeMap<String, String>()
        def sidecar = new TreeMap<String, String>()
        def platform = new TreeSet<String>()
        while (!pending.isEmpty()) {
            String name = pending.removeFirst()
            if (host.containsKey(name) || sidecar.containsKey(name) || platform.contains(name)) continue
            if (host.size() + sidecar.size() >= MAX_LINKED_LIBRARIES || pending.size() > 512) throw blocked('native dependency graph too large')
            if (!(name ==~ /lib[A-Za-z0-9._+-]+\.so/)) throw blocked('unexpected ELF dependency name')
            if (SYSTEM.contains(name)) {
                if (relevant.containsKey(name)) throw blocked('an approved archive shadows platform library ' + name)
                platform.add(name)
                continue
            }
            if (SPLIT_FFMPEG.contains(name)) throw blocked('split FFmpeg is not part of the 593 closure')
            boolean external = AbiApkPackaging.MPV_LIBRARIES.contains(name)
            if (!external && NOT_IN_HOST.contains(name)) throw blocked('dependency is excluded from the host: ' + name)
            def providers = relevant[name]
            String source = external ? Fingmi593MediaInputs.MPV_ARCHIVE :
                    (name == FFMPEG ? Fingmi593MediaInputs.FFMPEG_ARCHIVE : (name == CXX ? Fingmi593MediaInputs.MPV_ARCHIVE : null))
            if (!providers || (source != null && !providers.any { it.name == source })) throw blocked('missing native dependency ' + name)
            if (providers.size() != 1 && name != CXX) throw blocked('ambiguous native dependency ' + name)
            def payload = readLibrary(providers.find { source == null || it.name == source }, abi, name)
            def hash = hashBytes(payload)
            if (name == CXX && providers.any { hashBytes(readLibrary(it, abi, name)) != hash }) throw blocked('different C++ runtimes in approved media archives')
            def identity = MpvNativeLibraries.describeSidecarInput(payload, abi)
            if (identity.soname != name) throw blocked('wrong or renamed library ' + name)
            if (external) {
                if (!identity.needed.contains(FFMPEG) || name == 'libplayer.so' && !identity.needed.contains('libmpv.so')) {
                    throw blocked('sidecar must use the exact split-host FFmpeg and MPV contract')
                }
                sidecar[name] = hash
            } else {
                host[name] = hash
            }
            pending.addAll(identity.needed)
        }
        return [mediaReceiptSha256: approvedSha, abi: abi, sidecarLibraries: sidecar,
                hostLibraries: host, androidApi24Libraries: platform.toList()]
    }

    private static List<File> approvedArchives(File receipt, String sha, Collection<File> inputs) {
        if (receipt.name != Fingmi593MediaInputs.RECEIPT || Files.isSymbolicLink(receipt.toPath()) || !receipt.isFile() ||
                receipt.length() <= 0 || receipt.length() > 128 * 1024 || !(sha ==~ /[0-9a-f]{64}/)) {
            throw blocked('invalid approved media receipt')
        }
        def bytes = receipt.bytes
        if (bytes.length > 128 * 1024 || hashBytes(bytes) != sha) throw blocked('media receipt changed before native handoff')
        // The Python preflight already checks duplicate keys, source and legal approval.
        def records = new JsonSlurper().parse(bytes, 'UTF-8').archives
        if (!(records instanceof List) || records.size() != inputs.size()) throw blocked('approved archive list changed')
        Map<String, File> actual = [:]
        for (File file : inputs) {
            if (Files.isSymbolicLink(file.toPath()) || !file.isFile() ||
                    file.canonicalFile.parentFile != receipt.canonicalFile.parentFile ||
                    actual.putIfAbsent(file.name, file) != null) throw blocked('invalid approved archive location')
        }
        for (def record : records) {
            def archive = actual.remove(record.file)
            if (archive == null || !archive.withInputStream { hash(it) == record.sha256 }) throw blocked('approved archive content changed')
        }
        if (actual) throw blocked('unexpected archive') // includes a repeated receipt name
        return new ArrayList<File>(inputs).sort { it.name }
    }

    private static Map<String, List<File>> nativeEntries(List<File> inputs, String abi) {
        def result = [:].withDefault { [] }
        String prefix = "jni/${abi}/"
        for (File file : inputs) {
            new ZipFile(file).withCloseable { archive ->
                def entries = archive.entries()
                while (entries.hasMoreElements()) {
                    def entry = entries.nextElement()
                    if (!entry.directory && entry.name.startsWith(prefix)) {
                        def name = entry.name.substring(prefix.length())
                        if (name ==~ /lib[A-Za-z0-9._+-]+\.so/) {
                            if (result[name].contains(file)) throw blocked('duplicate native library entry ' + name)
                            result[name].add(file)
                        }
                    }
                }
            }
        }
        return result
    }

    private static byte[] readLibrary(File file, String abi, String name) {
        return new ZipFile(file).withCloseable { zip ->
            def matches = zip.entries().findAll { it.name == "jni/${abi}/${name}" }
            if (matches.size() != 1 || matches[0].size <= 0 || matches[0].size > MAX_LIBRARY) throw blocked('invalid native library size')
            zip.getInputStream(matches[0]).withCloseable { input ->
                byte[] bytes = input.readNBytes((int) matches[0].size + 1)
                if (bytes.length != matches[0].size) throw blocked('native member changed during reading')
                bytes
            }
        }
    }

    private static String hashBytes(byte[] bytes) {
        return MessageDigest.getInstance('SHA-256').digest(bytes).encodeHex().toString()
    }

    private static String hash(InputStream stream) {
        def digest = MessageDigest.getInstance('SHA-256')
        byte[] chunk = new byte[65536]
        int length
        while ((length = stream.read(chunk)) != -1) digest.update(chunk, 0, length)
        return digest.digest().encodeHex().toString()
    }

    private static GradleException blocked(String reason) {
        return new GradleException('BLOCKED_MPV593_HANDOFF: ' + reason)
    }
}
