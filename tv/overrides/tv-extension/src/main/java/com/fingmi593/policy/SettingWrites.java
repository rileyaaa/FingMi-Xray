package com.fingmi593.policy;

import java.util.function.BooleanSupplier;

/** Android preference writes can be visible in-process even when durable commit returns false. */
public final class SettingWrites {
    public enum Outcome { CONFIRMED, RESTORED, UNCONFIRMED }
    private SettingWrites() {}

    public static Outcome attempt(BooleanSupplier desired,BooleanSupplier restore) {
        if (admitted(desired)) return Outcome.CONFIRMED;
        return admitted(restore) ? Outcome.RESTORED : Outcome.UNCONFIRMED;
    }

    private static boolean admitted(BooleanSupplier write) {
        try { return write.getAsBoolean(); }
        catch (RuntimeException | LinkageError failed) { return false; }
    }
}
