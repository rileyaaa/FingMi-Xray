package com.fingmi.xray.service;

public final class XrayOperation {

    public static final int VALIDATE = 1;
    public static final int TEST = 2;
    public static final int START = 3;
    public static final int STOP = 4;
    public static final int RESET_SECURITY = 5;
    /** Asynchronous terminal event for the previously accepted START. */
    public static final int CORE_LOST = 6;

    private XrayOperation() {
    }
}
