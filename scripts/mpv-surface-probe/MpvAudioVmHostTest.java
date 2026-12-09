package com.fongmi.android.tv.probe;

/** The real JDK calls the same gate before any Android-compatible worker would start. */
public final class MpvAudioVmHostTest {
    private static native boolean nHasExactJavaVm();

    public static void main(String[] args) {
        if (args.length != 2) throw new IllegalArgumentException("library and expected result");
        if ("stub".equals(args[1])) {
            try {
                System.load(args[0]);
            } catch (UnsatisfiedLinkError badInitialization) {
                if (!badInitialization.getMessage().contains("JNI version")) throw badInitialization;
                System.out.println("PASS: actual FFmpeg JNI stub rejected at JNI_OnLoad");
                return;
            }
            throw new AssertionError("JNI stub loaded successfully");
        }
        if (!"registry".equals(args[1])) throw new IllegalArgumentException("expected exact registry");
        System.load(args[0]);
        if (!nHasExactJavaVm()) throw new AssertionError("no exact JavaVM or conflicting pointer accepted");
        System.out.println("PASS: real JVM registered in signed-source FFmpeg JNI registry");
    }
}
