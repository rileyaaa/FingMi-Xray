package com.fongmi.gradle

import org.gradle.api.GradleException
import org.gradle.api.Project
import org.gradle.api.file.Directory
import org.gradle.api.file.RegularFile
import org.gradle.api.provider.Provider
import org.gradle.api.tasks.Exec
import org.gradle.api.tasks.TaskProvider

/** Same approved external media set for the TV host and separately built MPV runtime. */
final class Fingmi593MediaInputs {
    static final String MPV_ARCHIVE = 'lib-mpvplayer-release.aar'
    static final String FFMPEG_ARCHIVE = 'lib-decoder-ffmpeg-release.aar'
    static final String RECEIPT = 'fingmi593-media-inputs.json'

    final Provider<Directory> directory
    final Provider<RegularFile> receiptFile
    final Provider<String> receiptSha256
    private final Provider<List<String>> archiveNames
    final TaskProvider<Exec> verification

    Fingmi593MediaInputs(Project project, Directory repository) {
        def repositoryFile = repository.asFile.canonicalFile
        directory = project.layout.dir(project.providers.gradleProperty('fingmiMediaDir').map { raw ->
            def supplied = new File(raw)
            if (!supplied.isAbsolute()) throw new GradleException('fingmiMediaDir must be an absolute external directory')
            def canonical = supplied.canonicalFile
            if (canonical.toPath().startsWith(repositoryFile.toPath())) {
                throw new GradleException('fingmiMediaDir must be outside the source checkout')
            }
            canonical
        })
        receiptFile = directory.map { it.file(RECEIPT) }
        def receipt = receiptFile.map { it.asFile }
        def fallbackReceipt = repository.file('fingmi593-media-inputs-missing.json').asFile
        receiptSha256 = project.providers.gradleProperty('fingmiMediaReceiptSha256').orElse('')
        def script = repository.file('scripts/fingmi593-media-preflight.py').asFile

        // AGP may query dependency artifacts before its task dependencies run.
        // Supply exact names from a successful pinned check, not a live wildcard
        // or an unverified path used as a Gradle transformation input.
        def preflight = project.providers.exec { spec ->
            spec.ignoreExitValue = true
            spec.workingDir(repositoryFile)
            spec.commandLine('python3', script, receipt.getOrElse(fallbackReceipt),
                    '--expected-receipt-sha256', receiptSha256.get(), '--print-archive-names')
        }
        archiveNames = preflight.result.zip(preflight.standardOutput.asText) { outcome, result ->
            if (outcome.exitValue != 0) {
                def message = preflight.standardError.asText.get().readLines().find { it.startsWith('BLOCKED_MEDIA593: ') }
                throw new GradleException(message ?: 'BLOCKED_MEDIA593: verification process failed')
            }
            def names = result.readLines()
            if (names.size() < 2 || names.size() > 64 || names.toSet().size() != names.size() ||
                    !names.every { it ==~ /[A-Za-z0-9._-]+\.aar/ } ||
                    !names.containsAll([MPV_ARCHIVE, FFMPEG_ARCHIVE])) {
                throw new GradleException('Invalid verified 593 media archive list')
            }
            names.asImmutable()
        }

        // Repeat immediately before native/packaging work. Both builds must
        // use the same read-only source directory for this to be a true lock.
        verification = project.tasks.register('verifyFingmi593MediaInputs', Exec) { task ->
            task.workingDir(repositoryFile)
            task.commandLine('python3', script, receipt.getOrElse(fallbackReceipt),
                    '--expected-receipt-sha256', receiptSha256.get())
        }
    }

    Provider<List<File>> getArchiveFiles() {
        archiveNames.zip(directory) { names, source -> names.collect { source.file(it).asFile } }
    }

    Provider<RegularFile> getMpvArchive() { verifiedArchive(MPV_ARCHIVE) }
    Provider<RegularFile> getFfmpegArchive() { verifiedArchive(FFMPEG_ARCHIVE) }

    private Provider<RegularFile> verifiedArchive(String name) {
        archiveNames.zip(directory) { names, source ->
            if (!names.contains(name)) throw new GradleException('Missing verified 593 media archive')
            source.file(name)
        }
    }
}
