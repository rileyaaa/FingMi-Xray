"""Late host-only media routing and standard MediaDrm integration."""
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE = "app/src/main/java/com/fongmi/android/tv/"

def require(ok, message):
    if not ok:
        raise RuntimeError("standard media host: " + message)

def blob(raw):
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()

def apply(src, root, menu_rows, env):
    fixed = {
        "player/engine/PlayerEngineFactory.java": {"057b5b940cf6c8aa170451c10fb6ae8f3532a6a4"},
        "player/media/MediaItemFactory.java": {"2214cacc5522779cfe05daa6a18be2a3cda20cf6"},
        "player/exo/ExoMediaSourceFactory.java": {"bdea72d8d9c6c957674c7e9134494b4ca7b47cff"},
        "player/exo/ExoPlayerEngine.java": {"85d9e5eab30abe5fe076f7f317aadb25f62cb52f", "4d846c471a308c5210b24a0e69f7667a52962f18"},
        "player/exo/ExoUtil.java": {"3854f2c178a2a0c73af4a258543ccb3950de7da9", "7ed63480e57b1ccdf5db941eb66c0ca83ff27998"},
    }
    for path in ("player/PlayerManager.java", "player/mpv/MpvPlayerEngine.java"):
        fixed[path] = {menu_rows[BASE + path]}
    changes = {}
    for name, hashes in fixed.items():
        p = root / (BASE + name)
        raw = p.read_bytes()
        require(p.resolve() == p and blob(raw) in hashes, "input drift " + name)
        text = raw.decode("utf-8")
        def edit(a, b="", count=1):
            nonlocal text
            require(a and text.count(a) == count, "anchor " + name + " " + a[:60])
            text = text.replace(a, b)
        if name.endswith("/PlayerEngineFactory.java"):
            edit("import androidx.media3.exoplayer.hls.CmgConfiguration;\n")
            edit(" && !isCmg(spec)", " && MediaItemFactory.unsupportedReason(spec) == null")
            edit(" || isCmg(spec)", "")
            edit("    private static boolean isCmg(PlaySpec spec) {\n        return CmgConfiguration.fromMediaUri(spec.getUri()) != null;\n    }\n\n")
            require("CmgConfiguration" not in text and "isCmg(" not in text, "CMG residue")
        elif name.endswith("/MediaItemFactory.java"):
            edit("import androidx.media3.common.C;\n", """import androidx.media3.common.C;
import androidx.media3.common.FileTypes;
import androidx.media3.common.MimeTypes;
import androidx.media3.exoplayer.drm.FrameworkMediaDrm;
import com.github.catvod.utils.Auth;
""")
            edit("import java.util.UUID;\n", "import java.util.UUID;\nimport java.util.Set;\nimport java.util.Locale;\n")
            edit("        Uri uri = spec.getUri();\n", """        String unsupported = unsupportedReason(spec);
        if (unsupported != null) throw new IllegalArgumentException(unsupported);
        Uri uri = spec.getUri();
""")
            edit(".setTag(spec.getAuth())", ".setTag(mediaTag(spec))")
            start = text.index("    private static boolean standardScheme(")
            end = text.index("    private record SubtitleFlags", start)
            edit(text[start:end], '''    private static boolean standardScheme(UUID scheme) {
        if (!(C.WIDEVINE_UUID.equals(scheme) || C.PLAYREADY_UUID.equals(scheme) || C.CLEARKEY_UUID.equals(scheme))) return false;
        try { return FrameworkMediaDrm.isCryptoSchemeSupported(scheme); }
        catch (RuntimeException | LinkageError unsupported) { return false; }
    }

    private static byte[] localJwk(Drm drm) {
        if (drm == null || !C.CLEARKEY_UUID.equals(drm.getUUID()) || drm.isForceKey() || !drm.getHeader().isEmpty()) return null;
        String type = drm.getType().toLowerCase(Locale.ROOT);
        if (!Set.of("clearkey", "org.w3.clearkey").contains(type)) return null;
        return CandidateMediaPolicy.localJwk(drm.getKey());
    }

    public static boolean supportsDrm(Drm drm) {
        return drm == null || standardScheme(drm.getUUID()) &&
                (localJwk(drm) != null || StandardDrmPolicy.permits(true, drm.getKey(), drm.isForceKey()));
    }

    public static boolean supportsDrmConfiguration(MediaItem item) {
        if (item.localConfiguration == null) return false;
        MediaItem.DrmConfiguration drm = item.localConfiguration.drmConfiguration;
        if (item.localConfiguration.tag instanceof LocalLicense) {
            return drm != null && C.CLEARKEY_UUID.equals(drm.scheme) && standardScheme(drm.scheme)
                    && drm.licenseUri == null && !drm.forceDefaultLicenseUri && drm.licenseRequestHeaders.isEmpty()
                    && drm.getKeySetId() == null;
        }
        if (drm != null && drm.licenseUri != null && !("http".equals(drm.licenseUri.getScheme()) || "https".equals(drm.licenseUri.getScheme()))) return false;
        return drm == null || StandardDrmPolicy.permits(standardScheme(drm.scheme),
                drm.licenseUri == null ? null : drm.licenseUri.toString(), drm.forceDefaultLicenseUri);
    }

    private static final class LocalLicense {
        private final Auth.Context auth;
        private final byte[] jwk;
        private LocalLicense(Auth.Context auth, byte[] jwk) {
            this.auth = auth;
            this.jwk = jwk.clone();
        }
    }

    private static Object mediaTag(PlaySpec spec) {
        byte[] jwk = localJwk(spec.getDrm());
        return jwk == null ? spec.getAuth() : new LocalLicense(spec.getAuth(), jwk);
    }

    public static Auth.Context extractAuth(MediaItem item) {
        Object tag = item.localConfiguration == null ? null : item.localConfiguration.tag;
        if (tag instanceof LocalLicense license) return license.auth;
        return tag instanceof Auth.Context auth ? auth : null;
    }

    public static byte[] getLocalJwk(MediaItem item) {
        return item.localConfiguration != null && item.localConfiguration.tag instanceof LocalLicense license
                ? license.jwk.clone() : null;
    }

    public static String unsupportedSource(Uri uri, String mime, boolean drm) {
        if (uri == null) return "Missing media source";
        Set<String> names = uri.isHierarchical() ? uri.getQueryParameterNames() : Set.of();
        String scheme = uri.getScheme(), fragment = uri.getFragment();
        if (CandidateMediaPolicy.explicitCmg(scheme, mime, names, fragment)) return "CMG HLS is unsupported";
        if (CandidateMediaPolicy.explicitDiscMenu(scheme, mime, names, fragment)) return "Full-disc menu is unsupported";
        if (drm && ("rtsp".equalsIgnoreCase(scheme) || "rtspt".equalsIgnoreCase(scheme)
                || FileTypes.inferFileTypeFromUri(uri) == FileTypes.ISO || MimeTypes.VIDEO_ISO.equals(mime)))
            return "DRM source type is unsupported";
        return null;
    }

    public static String unsupportedReason(PlaySpec spec) {
        if (spec == null || spec.getUrl() == null || spec.getUrl().isEmpty()) return "Missing media source";
        if (!supportsDrm(spec.getDrm())) return "Unsupported DRM license configuration";
        try {
            String reason = unsupportedSource(Uri.parse(spec.getUrl()), spec.getFormat(), spec.getDrm() != null);
            if (reason != null) return reason;
            reason = unsupportedSource(spec.getUri(), spec.getFormat(), spec.getDrm() != null);
            if (reason != null) return reason;
            for (ConcatenatingUrl.Segment segment : ConcatenatingUrl.parse(spec.getUri().toString())) {
                reason = unsupportedSource(Uri.parse(segment.url()), spec.getFormat(), spec.getDrm() != null);
                if (reason != null) return reason;
            }
            return null;
        } catch (RuntimeException invalid) { return "Invalid media source"; }
    }

    private static MediaItem.DrmConfiguration buildDrmConfig(Drm drm) {
        if (drm == null) return null;
        if (!supportsDrm(drm)) throw new IllegalArgumentException("Unsupported DRM license configuration");
        UUID scheme = drm.getUUID();
        String license = localJwk(drm) != null ? null : drm.getKey();
        // The fixed public Media3 provider distinguishes http via startsWith("http").
        if (license != null && !license.isEmpty()) license = Uri.parse(license).normalizeScheme().toString();
        return new MediaItem.DrmConfiguration.Builder(scheme).setMultiSession(!C.CLEARKEY_UUID.equals(scheme))
                .setForceDefaultLicenseUri(drm.isForceKey()).setLicenseRequestHeaders(drm.getHeader())
                .setLicenseUri(license == null || license.isEmpty() ? null : license).build();
    }

''')
        elif name.endswith("/ExoUtil.java"):
            edit("return item.localConfiguration != null && item.localConfiguration.tag instanceof Auth.Context auth ? auth : null;",
                 "return com.fongmi.android.tv.player.media.MediaItemFactory.extractAuth(item);")
        elif name.endswith("/ExoMediaSourceFactory.java"):
            # Public Matroska extractor retains ordinary Cues seeking by default.
            edit(".setMatroskaExtractorFlagsForHttpSources(MatroskaExtractor.FLAG_DEFER_SEEK_FOR_CUES)", "")
            edit("import androidx.media3.exoplayer.drm.DefaultDrmSessionManagerProvider;\n", """import androidx.media3.exoplayer.drm.DefaultDrmSessionManagerProvider;
import androidx.media3.exoplayer.drm.DefaultDrmSessionManager;
import androidx.media3.exoplayer.drm.FrameworkMediaDrm;
import androidx.media3.exoplayer.drm.LocalMediaDrmCallback;
""")
            edit("MediaItemFactory.supportsDrmConfiguration(drm)", "MediaItemFactory.supportsDrmConfiguration(mediaItem)")
            edit("        String sourceScheme = mediaItem.localConfiguration.uri.getScheme();", """        String rejection = MediaItemFactory.unsupportedSource(mediaItem.localConfiguration.uri, mediaItem.localConfiguration.mimeType, drm != null);
        if (rejection != null) throw new IllegalArgumentException(rejection);
        String sourceScheme = mediaItem.localConfiguration.uri.getScheme();""")
            edit("        for (ConcatenatingUrl.Segment segment : segments) builder.add(factory.createMediaSource(mediaItem.buildUpon().setUri(UriUtil.uri(segment.url())).build()), segment.durationMs());", """        for (ConcatenatingUrl.Segment segment : segments) {
            android.net.Uri uri = UriUtil.uri(segment.url());
            String reason = MediaItemFactory.unsupportedSource(uri, mediaItem.localConfiguration.mimeType, drm != null);
            if (reason != null) throw new IllegalArgumentException(reason);
            builder.add(factory.createMediaSource(mediaItem.buildUpon().setUri(uri).build()), segment.durationMs());
        }""")
            edit("        if (proxy != null) {\n            DefaultDrmSessionManagerProvider drm = new DefaultDrmSessionManagerProvider();", """        byte[] jwk = MediaItemFactory.getLocalJwk(mediaItem);
        if (jwk != null) {
            MediaItem.DrmConfiguration config = mediaItem.localConfiguration.drmConfiguration;
            DefaultDrmSessionManager manager = new DefaultDrmSessionManager.Builder()
                    .setUuidAndExoMediaDrmProvider(C.CLEARKEY_UUID, FrameworkMediaDrm.DEFAULT_PROVIDER)
                    .setMultiSession(config.multiSession)
                    .setPlayClearSamplesWithoutKeys(config.playClearContentWithoutKey)
                    .build(new LocalMediaDrmCallback(jwk));
            manager.setMode(DefaultDrmSessionManager.MODE_PLAYBACK, null);
            factory.setDrmSessionManagerProvider(item -> {
                if (item.localConfiguration == null || item.localConfiguration.tag != mediaItem.localConfiguration.tag
                        || !MediaItemFactory.supportsDrmConfiguration(item))
                    throw new IllegalArgumentException("Invalid local license ownership");
                return manager;
            });
        } else if (proxy != null) {
            DefaultDrmSessionManagerProvider drm = new DefaultDrmSessionManagerProvider();""")
        elif name.endswith("/ExoPlayerEngine.java"):
            # Keep attached-item ownership and use the fixed public Player API.
            edit("        player.seekToPreloadedMediaItem(index, session.getPreloadStartPositionMs());", "        if (!player.isCommandAvailable(androidx.media3.common.Player.COMMAND_SEEK_TO_MEDIA_ITEM)) return false;\n        player.seekTo(index, session.getPreloadStartPositionMs());")
            edit("        if (!MediaItemFactory.supportsDrm(spec.getDrm())) return false;", "        if (MediaItemFactory.unsupportedReason(spec) != null) return false;")
            edit("        if (IsoDiscPreparation.isIso(item)) return false;\n        this.spec = spec;", "        this.spec = spec;")
            edit("endingSource = new EndTrimMediaSource(source, this.spec.getEnding());", "endingSource = IsoDiscPreparation.isIso(item) ? null : new EndTrimMediaSource(source, this.spec.getEnding());")
            edit("!MediaItemFactory.supportsDrm(spec.getDrm())", "MediaItemFactory.unsupportedReason(spec) != null")
        elif name.endswith("/PlayerManager.java"):
            start = text.index("        if (!MediaItemFactory.supportsDrm(spec.getDrm())) {")
            end = text.index("        PlaySpec expected = spec;", start)
            edit(text[start:end], """        String unsupported = MediaItemFactory.unsupportedReason(spec);
        if (unsupported != null) {
            rejectUnsupportedPlayback(unsupported);
            return;
        }
""")
            edit("""        if (engine.getType() == PlayerEngine.Type.EXO && IsoDiscPreparation.isIso(MediaItemFactory.from(spec))) {
            rejectUnsupportedPlayback("ISO playback on Exo is unavailable in this build");
            return;
        }
""", """        unsupported = MediaItemFactory.unsupportedReason(spec);
        if (unsupported != null) {
            rejectUnsupportedPlayback(unsupported);
            return;
        }
""")
        elif name.endswith("/MpvPlayerEngine.java"):
            edit("if (spec.getDrm() != null) return false;", "if (spec.getDrm() != null || MediaItemFactory.unsupportedReason(spec) != null) return false;")
        changes[p] = text.encode("utf-8")
    source = src / "migration/private-media/CandidateMediaPolicy.java"
    require(blob(source.read_bytes()) == "7983e0c33b195557551047184083a22e2aff040d", "policy identity")
    target = root / (BASE + "player/media/CandidateMediaPolicy.java")
    require(not target.exists() and not target.is_symlink(), "policy collision")
    changes[target] = source.read_bytes()
    contract = src / "migration/private-media/CandidateMediaPolicyContract.java"
    require(blob(contract.read_bytes()) == "b11a66dffc41f4ec0e59dc709388ac1ae5ee51fb", "contract identity")
    # Use the real, already resolved Gson dependency. Do not fetch a second binary.
    cache = Path(env["GRADLE_USER_HOME"]) / "caches/modules-2/files-2.1/com.google.code.gson/gson/2.15.0"
    jars = sorted(cache.glob("*/gson-2.15.0.jar"))
    require(jars and len({hashlib.sha256(j.read_bytes()).hexdigest() for j in jars}) == 1,
            "fixed Gson dependency unavailable or inconsistent")
    with tempfile.TemporaryDirectory(prefix="candidate-media-policy-", dir=root.parent) as tmp:
        java = Path(env["JAVA_HOME"]) / "bin"
        subprocess.run([str(java / "javac"), "-cp", str(jars[0]), "-d", tmp, str(source), str(contract)],
                       check=True, env=env, timeout=45)
        subprocess.run([str(java / "java"), "-cp", tmp + ":" + str(jars[0]),
                        "com.fongmi.android.tv.player.media.CandidateMediaPolicyContract"],
                       check=True, env=env, timeout=45)
    for p, data in changes.items():
        p.write_bytes(data)
        require(p.read_bytes() == data, "write drift")
        print("STANDARD_MEDIA_HOST_SOURCE", p.relative_to(root), blob(data), flush=True)
    print("PASS_STANDARD_MEDIA_HOST_PROJECTION", len(changes), "DEVICE_PLAYBACK_NOT_RUN", flush=True)
