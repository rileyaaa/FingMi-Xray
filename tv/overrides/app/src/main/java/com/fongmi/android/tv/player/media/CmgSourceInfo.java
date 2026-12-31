// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player.media;

/** Immutable routing metadata only, not an implementation of a private CMG decoder.
 * Standard HLS and authorized platform DRM remain owned by the normal source factory. */
public record CmgSourceInfo(String referencePage) {
    public CmgSourceInfo {
        java.net.URI uri=java.net.URI.create(referencePage);
        if (!"https".equals(uri.getScheme()) || !"www.yangshipin.cn".equals(uri.getHost())
                || uri.getUserInfo()!=null || uri.getFragment()!=null)
            throw new IllegalArgumentException("Invalid source reference page");
    }
    public interface Provider { CmgSourceInfo getCmgConfiguration(); }
}
