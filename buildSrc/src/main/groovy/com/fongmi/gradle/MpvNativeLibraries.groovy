package com.fongmi.gradle

import org.gradle.api.GradleException

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import java.util.zip.ZipFile

class MpvNativeLibraries {

    private static final Set<String> SPLIT_FFMPEG = ['libavcodec.so', 'libavdevice.so', 'libavfilter.so', 'libavformat.so', 'libavutil.so', 'libswresample.so', 'libswscale.so'].toSet().asImmutable()

    static Map<String, String> hostLibraries(File mpvArchive, File ffmpegArchive, String abi) {
        def hashes = [:]
        new ZipFile(mpvArchive).withCloseable { archive ->
            if (SPLIT_FFMPEG.any { archive.getEntry("jni/${abi}/${it}") != null }) throw new GradleException("Split FFmpeg libraries remain for ${abi}; rebuild native artifacts")
            for (def name : AbiApkPackaging.MPV_LIBRARIES) {
                def dependencies = requireUnifiedFfmpeg(archive, name, abi)
                if (name == 'libplayer.so' && !dependencies.contains('libmpv.so')) throw new GradleException("libplayer.so must use libmpv.so for ${abi}")
            }
            def cxx = readLibrary(archive, 'libc++_shared.so', abi)
            needed(cxx, abi)
            hashes['libc++_shared.so'] = sha256(cxx)
        }
        new ZipFile(ffmpegArchive).withCloseable { archive ->
            if (SPLIT_FFMPEG.any { archive.getEntry("jni/${abi}/${it}") != null }) throw new GradleException("Split FFmpeg libraries remain for ${abi}; rebuild native artifacts")
            requireUnifiedFfmpeg(archive, 'libffmpegJNI.so', abi)
            if (archive.getEntry("jni/${abi}/libffmpegDoviJNI.so") != null) requireUnifiedFfmpeg(archive, 'libffmpegDoviJNI.so', abi)
            def ffmpeg = readLibrary(archive, 'libffmpeg.so', abi)
            if (!Collections.disjoint(needed(ffmpeg, abi), SPLIT_FFMPEG)) throw new GradleException("libffmpeg.so depends on split FFmpeg libraries for ${abi}")
        }
        return hashes
    }

    private static Set<String> requireUnifiedFfmpeg(ZipFile archive, String name, String abi) {
        def dependencies = needed(readLibrary(archive, name, abi), abi)
        if (!dependencies.contains('libffmpeg.so') || !Collections.disjoint(dependencies, SPLIT_FFMPEG)) throw new GradleException("${name} must use unified libffmpeg.so for ${abi}; rebuild native artifacts")
        return dependencies
    }

    private static byte[] readLibrary(ZipFile archive, String name, String abi) {
        def entries = archive.entries().findAll { it.name == "jni/${abi}/${name}" }
        if (entries.size() != 1 || entries[0].size <= 0 || entries[0].size > 128L * 1024 * 1024) throw new GradleException("Missing or invalid ${name} for ${abi} in ${archive.name}")
        return archive.getInputStream(entries[0]).withCloseable { it.readAllBytes() }
    }

    static Set<String> needed(byte[] bytes, String abi) {
        boolean wide = abi == 'arm64-v8a'
        if (!AbiApkPackaging.ABI_FLAVORS.containsValue(abi) || bytes.length < (wide ? 64 : 52)) throw new GradleException("Invalid ELF for ${abi}")
        def data = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        if (data.getInt(0) != 0x464c457f || data.get(4) != (wide ? 2 : 1) || data.get(5) != 1 || data.getShort(18) != (wide ? 183 : 40)) throw new GradleException("ELF ABI mismatch for ${abi}")
        try {
            def segments = readSegments(data, wide, bytes.length)
            def dynamic = readDynamic(data, wide, segments.dynamic)
            return readDependencies(bytes, segments.loads, dynamic)
        } catch (IndexOutOfBoundsException exception) {
            throw new GradleException("Invalid ELF dynamic data for ${abi}", exception)
        }
    }

    /** Additional 593 producer checks; legacy Mobile still uses needed()/hostLibraries(). */
    static Map describeSidecarInput(byte[] bytes, String abi) {
        boolean wide = abi == 'arm64-v8a'
        def dependencies = needed(bytes, abi)
        def data = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        if (data.getShort(16) != 3 || data.get(6) != 1) throw new GradleException("MPV input is not a shared ELF for ${abi}")
        def segments = readSegments(data, wide, bytes.length)
        def dynamic = readDynamic(data, wide, segments.dynamic)
        if (!dynamic.terminated || dynamic.sonames.size() != 1 || dynamic.unsafe ||
                dynamic.names.size() != dependencies.size()) {
            throw new GradleException("Invalid MPV shared dependency metadata for ${abi}")
        }
        if (!segments.loads || segments.loads.any {
            it.start < 0 || it.address < 0 || it.length < 0 ||
                    it.start > bytes.length || it.length > bytes.length - it.start
        }) throw new GradleException("Invalid MPV load range for ${abi}")
        if (wide && segments.loads.any {
            it.align < 16384 || (it.align & (it.align - 1)) != 0 || it.start % 16384 != it.address % 16384
        }) throw new GradleException("Invalid MPV load alignment for ${abi}")
        def table = stringTable(bytes, segments.loads, dynamic, true)
        def soname = readDependency(bytes, table, dynamic.stringsSize, dynamic.sonames[0])
        return [soname: soname, needed: dependencies]
    }

    private static Map readSegments(ByteBuffer data, boolean wide, int size) {
        long headers = wide ? data.getLong(32) : Integer.toUnsignedLong(data.getInt(28))
        int stride = Short.toUnsignedInt(data.getShort(wide ? 54 : 42))
        int count = Short.toUnsignedInt(data.getShort(wide ? 56 : 44))
        if (stride < (wide ? 56 : 32) || count == 0) throw new GradleException('Invalid ELF program headers')
        def loads = []
        def dynamic = null
        for (int index = 0; index < count; index++) {
            int position = offset(headers + (long) index * stride, stride, size)
            int type = data.getInt(position)
            long start = wide ? data.getLong(position + 8) : Integer.toUnsignedLong(data.getInt(position + 4))
            long address = wide ? data.getLong(position + 16) : Integer.toUnsignedLong(data.getInt(position + 8))
            long length = wide ? data.getLong(position + 32) : Integer.toUnsignedLong(data.getInt(position + 16))
            long align = wide ? data.getLong(position + 48) : Integer.toUnsignedLong(data.getInt(position + 28))
            if (type == 1) loads.add([start: start, address: address, length: length, align: align])
            if (type == 2) dynamic = [start: offset(start, length, size), length: length]
        }
        if (dynamic == null) throw new GradleException('Missing ELF dynamic segment')
        return [loads: loads, dynamic: dynamic]
    }

    private static Map readDynamic(ByteBuffer data, boolean wide, Map dynamic) {
        long strings = -1
        long stringsSize = -1
        def names = []
        def sonames = []
        boolean unsafe = false
        boolean terminated = false
        int step = wide ? 16 : 8
        for (long position = dynamic.start; position + step <= dynamic.start + dynamic.length; position += step) {
            long tag = wide ? data.getLong((int) position) : data.getInt((int) position)
            long value = wide ? data.getLong((int) position + 8) : Integer.toUnsignedLong(data.getInt((int) position + 4))
            if (tag == 0) { terminated = true; break }
            if (tag == 1) names.add(value)
            if (tag == 14) sonames.add(value)
            if (tag in [15L, 22L, 29L, 0x7ffffffdL, 0x7fffffffL] || tag == 30 && (value & 4L) != 0) unsafe = true
            if (tag == 5) strings = value
            if (tag == 10) stringsSize = value
        }
        return [strings: strings, stringsSize: stringsSize, names: names, sonames: sonames, terminated: terminated, unsafe: unsafe]
    }

    private static Set<String> readDependencies(byte[] bytes, List loads, Map dynamic) {
        long stringsSize = dynamic.stringsSize
        int start = stringTable(bytes, loads, dynamic, false)
        def result = new LinkedHashSet<String>()
        for (long name : dynamic.names) result.add(readDependency(bytes, start, stringsSize, name))
        return result
    }

    private static int stringTable(byte[] bytes, List loads, Map dynamic, boolean completeSegment) {
        long strings = dynamic.strings
        long size = dynamic.stringsSize
        def segment = loads.find { strings >= it.address && strings - it.address < it.length }
        if (!segment || size <= 0 || completeSegment && size > segment.length - (strings - segment.address)) {
            throw new GradleException('Missing or incomplete ELF string table')
        }
        return offset(segment.start + strings - segment.address, size, bytes.length)
    }

    private static String readDependency(byte[] bytes, int start, long stringsSize, long name) {
        if (name < 0 || name >= stringsSize) throw new GradleException('Invalid ELF dependency')
        int end = start + (int) name
        while (end < start + stringsSize && bytes[end] != 0) end++
        if (end == start + stringsSize) throw new GradleException('Unterminated ELF dependency')
        return new String(bytes, start + (int) name, end - start - (int) name, 'UTF-8')
    }

    private static int offset(long start, long length, int size) {
        if (start < 0 || length < 0 || start > size || length > size - start) throw new GradleException('ELF data outside file')
        return (int) start
    }

    private static String sha256(byte[] bytes) {
        return MessageDigest.getInstance('SHA-256').digest(bytes).encodeHex().toString()
    }
}
