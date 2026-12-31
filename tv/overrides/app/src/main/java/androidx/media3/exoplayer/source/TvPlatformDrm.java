package androidx.media3.exoplayer.source;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.datasource.DataSchemeDataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.exoplayer.drm.DefaultDrmSessionManager;
import androidx.media3.exoplayer.drm.DrmSessionManager;
import androidx.media3.exoplayer.drm.DrmSessionManagerProvider;
import androidx.media3.exoplayer.drm.FrameworkMediaDrm;
import androidx.media3.exoplayer.drm.LocalMediaDrmCallback;
import java.io.IOException;

/** Only a declared local ClearKey response is a local session. Android remains the authority. */
final class TvPlatformDrm {
    private TvPlatformDrm() {}

    static DrmSessionManagerProvider local(MediaItem.DrmConfiguration config) {
        if (config == null || config.licenseUri == null ||
                !"data".equalsIgnoreCase(config.licenseUri.getScheme())) return null;
        if (!C.CLEARKEY_UUID.equals(config.scheme) || config.getKeySetId() != null ||
                !TvMediaPolicy.jsonResponse(config.licenseUri.toString())) return item -> DrmSessionManager.DRM_UNSUPPORTED;
        var input = new DataSchemeDataSource();
        try {
            long size = input.open(new DataSpec(config.licenseUri));
            if (size <= 0 || size > 64 * 1024) return item -> DrmSessionManager.DRM_UNSUPPORTED;
            byte[] response = new byte[(int) size];
            if (input.read(response, 0, response.length) != response.length)
                return item -> DrmSessionManager.DRM_UNSUPPORTED;
            var manager = new DefaultDrmSessionManager.Builder()
                    .setUuidAndExoMediaDrmProvider(C.CLEARKEY_UUID, FrameworkMediaDrm.DEFAULT_PROVIDER)
                    .setMultiSession(config.multiSession)
                    .build(new LocalMediaDrmCallback(response));
            return item -> item.localConfiguration != null && config.equals(item.localConfiguration.drmConfiguration)
                    ? manager : DrmSessionManager.DRM_UNSUPPORTED;
        } catch (IOException | RuntimeException invalid) {
            return item -> DrmSessionManager.DRM_UNSUPPORTED;
        } finally {
            input.close();
        }
    }
}
