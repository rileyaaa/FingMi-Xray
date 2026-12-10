package com.fongmi.gradle

import org.gradle.api.DefaultTask
import org.gradle.api.file.ConfigurableFileCollection
import org.gradle.api.file.RegularFileProperty
import org.gradle.api.provider.ListProperty
import org.gradle.api.provider.Property
import org.gradle.api.tasks.Input
import org.gradle.api.tasks.InputFile
import org.gradle.api.tasks.InputFiles
import org.gradle.api.tasks.Optional
import org.gradle.api.tasks.PathSensitive
import org.gradle.api.tasks.PathSensitivity
import org.gradle.api.tasks.TaskAction

abstract class VerifyMpvNativeTask extends DefaultTask {

    @InputFile
    @PathSensitive(PathSensitivity.NONE)
    abstract RegularFileProperty getMpvArchive()

    @InputFile
    @PathSensitive(PathSensitivity.NONE)
    abstract RegularFileProperty getFfmpegArchive()

    @Input
    abstract ListProperty<String> getAbis()

    @Optional
    @InputFile
    @PathSensitive(PathSensitivity.NONE)
    abstract RegularFileProperty getMpvHandoffReceipt()

    @Optional
    @Input
    abstract Property<String> getMpvHandoffApproval()

    @InputFiles
    @PathSensitive(PathSensitivity.NAME_ONLY)
    abstract ConfigurableFileCollection getMpvHandoffArchives()

    @TaskAction
    void verifyNativeLibraries() {
        for (def abi : abis.get()) {
            MpvNativeLibraries.hostLibraries(mpvArchive.get().asFile, ffmpegArchive.get().asFile, abi)
            if (mpvHandoffApproval.isPresent()) {
                MpvSidecarHandoff.inspect(mpvHandoffReceipt.get().asFile,
                        mpvHandoffApproval.get(), mpvHandoffArchives.files, abi)
            }
        }
    }
}
