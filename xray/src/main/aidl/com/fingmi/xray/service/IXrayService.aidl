package com.fingmi.xray.service;

import com.fingmi.xray.service.IXrayCallback;

interface IXrayService {
    void validate(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback);
    void test(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback);
    void start(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback);
    void stop(long operationId, long ownerId, IXrayCallback callback);
    void resetSecurity(long operationId, String deletionToken, IXrayCallback callback);
    void cancel(int operation, long operationId);
    void checkSave(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback);
}
