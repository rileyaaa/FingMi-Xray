#!/usr/bin/env python3
"""Exact staged-to-final host foreground repair; no changes to historical port pins."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROWS = json.loads("{\n  \"app/src/main/java/com/fingmi/integration/recovery/FongMiNetworkRecovery.java\": {\n    \"base\": \"6b4495c6fdc7fab013cc2f38ab37a7937dfc6a72\",\n    \"edits\": [\n      [\n        \"        lifecycle = TvNetworkLifecycle.get(application, new TvNetworkLifecycle.Renderer() {\\n            @Override public void start() { TvDlnaLifecycle.start(application); }\\n            @Override public void stop() { TvDlnaLifecycle.stop(application); }\\n        });\",\n        \"        lifecycle = install(application);\"\n      ],\n      [\n        \"    private static boolean hasInternetCapability(Context context) {\",\n        \"    /** Install before the first Activity, including direct playback entry. */\\n    public static TvNetworkLifecycle install(Application application) {\\n        return TvNetworkLifecycle.get(application, new TvNetworkLifecycle.Renderer() {\\n            @Override public void start() { TvDlnaLifecycle.start(application); }\\n            @Override public void stop() { TvDlnaLifecycle.stop(application); }\\n        });\\n    }\\n\\n    private static boolean hasInternetCapability(Context context) {\"\n      ],\n      [\n        \"    private final TvNetworkLifecycle lifecycle;\",\n        \"    private final TvNetworkLifecycle lifecycle;\\n    private final Runnable generationListener = this::check;\"\n      ],\n      [\n        \"                    @Override public void clearSpiders(Runnable after) { BaseLoader.get().clear(after); }\",\n        \"                    @Override public void clearSpiders(Runnable after) { BaseLoader.get().clear(after); }\\n                    @Override public void clearSpiders(Runnable after, Runnable failed, boolean retry) {\\n                        BaseLoader.get().clearForNetworkRecovery(after, failed, failed, retry);\\n                    }\\n                    @Override public void clearSpiders(Runnable after, Runnable failed, Runnable deferred, boolean retry) {\\n                        BaseLoader.get().clearForNetworkRecovery(after, failed, deferred, retry);\\n                    }\"\n      ],\n      [\n        \"                });\\n    }\\n\",\n        \"                });\\n        TvNetworkLifecycle.addGenerationListener(generationListener);\\n    }\\n\"\n      ],\n      [\n        \"    @Override public void close() { coordinator.close(); }\",\n        \"    @Override public void close() {\\n        TvNetworkLifecycle.removeGenerationListener(generationListener);\\n        coordinator.close();\\n    }\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/App.java\": {\n    \"base\": \"9ea49858b4f7193a94f0fbac3058f1a6c5ef49da\",\n    \"edits\": [\n      [\n        \"        Notify.createChannel();\\n        registerActivityLifecycleCallbacks(this);\",\n        \"        Notify.createChannel();\\n        if (isMainProcess()) com.fingmi.integration.recovery.FongMiNetworkRecovery.install(this);\\n        registerActivityLifecycleCallbacks(this);\"\n      ]\n    ]\n  },\n  \"app/src/mobile/java/com/fongmi/android/tv/ui/fragment/VodFragment.java\": {\n    \"base\": \"d72a9126c405fb246afe60dc8034b1dba6bd4f31\",\n    \"edits\": [\n      [\n        \"    private void homeContent() {\",\n        \"    public void cancelNetworkRecoveryRequests() {\\n        if (mViewModel != null) mViewModel.cancelResultRequest();\\n    }\\n\\n    public void recoverNetworkContent() {\\n        if (mViewModel != null && isAdded() && getView() != null) homeContent();\\n    }\\n\\n    private void homeContent() {\"\n      ]\n    ]\n  },\n  \"app/src/mobile/java/com/fongmi/android/tv/ui/activity/HomeActivity.java\": {\n    \"base\": \"10c378cbfd52a0f111cf4530b8c0003901a79d50\",\n    \"edits\": [\n      [\n        \"import com.fongmi.android.tv.App;\",\n        \"import com.fingmi.integration.recovery.FongMiNetworkRecovery;\\nimport com.fongmi.android.tv.App;\"\n      ],\n      [\n        \"    private boolean actionReady;\",\n        \"    private boolean actionReady;\\n    private boolean recoveryResumed;\\n    private FongMiNetworkRecovery mNetworkRecovery;\"\n      ],\n      [\n        \"        initFragment(savedInstanceState);\\n        Updater.get().start(this, false);\",\n        \"        initFragment(savedInstanceState);\\n        mNetworkRecovery = new FongMiNetworkRecovery(getApplication(),\\n                () -> {\\n                    new ViewModelProvider(this).get(SiteViewModel.class).cancelResultRequest();\\n                    for (Fragment fragment : getSupportFragmentManager().getFragments()) {\\n                        if (fragment instanceof VodFragment vod) vod.cancelNetworkRecoveryRequests();\\n                    }\\n                },\\n                () -> { },\\n                () -> actionReady && recoveryResumed && !isFinishing() && !isDestroyed(),\\n                () -> {\\n                    for (Fragment fragment : getSupportFragmentManager().getFragments()) {\\n                        if (fragment instanceof VodFragment vod) vod.recoverNetworkContent();\\n                    }\\n                });\\n        Updater.get().start(this, false);\"\n      ],\n      [\n        \"    private void onConfigReady() {\\n        actionReady = true;\\n        consumeAction();\\n    }\",\n        \"    private void onConfigReady() {\\n        if (isFinishing() || isDestroyed()) return;\\n        actionReady = true;\\n        consumeAction();\\n        checkNetworkRecovery();\\n    }\\n\\n    private void checkNetworkRecovery() {\\n        if (actionReady && recoveryResumed && !isFinishing() && !isDestroyed()\\n                && mNetworkRecovery != null) mNetworkRecovery.check();\\n    }\\n\\n    @Override\\n    protected void onResume() {\\n        super.onResume();\\n        recoveryResumed = true;\\n        checkNetworkRecovery();\\n    }\\n\\n    @Override\\n    public void onWindowFocusChanged(boolean hasFocus) {\\n        super.onWindowFocusChanged(hasFocus);\\n        if (hasFocus) checkNetworkRecovery();\\n    }\\n\\n    @Override\\n    protected void onPause() {\\n        recoveryResumed = false;\\n        super.onPause();\\n    }\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n        if (--instanceCount\",\n        \"    protected void onDestroy() {\\n        recoveryResumed = false;\\n        if (mNetworkRecovery != null) {\\n            mNetworkRecovery.close();\\n            mNetworkRecovery = null;\\n        }\\n        if (--instanceCount\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java\": {\n    \"base\": \"c7a3a03290da7f28bf65cdb6ef7aae9bcbabe850\",\n    \"edits\": [\n      [\n        \"    private PlaybackResume pendingResume;\",\n        \"    private PlaybackResume pendingResume;\\n    private boolean playbackRecoveryResumed;\\n    private final Runnable playbackNetworkListener = this::checkPlaybackNetworkGeneration;\\n    private long playbackNetworkGeneration = com.fingmi.tvrecovery.TvNetworkLifecycle.generation();\"\n      ],\n      [\n        \"    private void activateService() {\",\n        \"    /** Wake directly into either host's existing playback; do not replace its transport. */\\n    private void checkPlaybackNetworkGeneration() {\\n        if (!playbackRecoveryResumed || isFinishing() || isDestroyed()\\n                || !isNativePlaybackCurrent() || !player().hasPlaySpec()) return;\\n        long generation = com.fingmi.tvrecovery.TvNetworkLifecycle.generation();\\n        if (playbackNetworkGeneration == generation) return;\\n        playbackNetworkGeneration = generation;\\n        // Only retire idle sockets; never cancel active playback or change proxy/trust.\\n        OkHttp.dns().resetForNetworkChange();\\n        player().getPlaybackHttpClient(OkHttp.player()).connectionPool().evictAll();\\n    }\\n\\n    protected void onPlaybackBindingReady() {}\\n\\n    private void activateService() {\"\n      ],\n      [\n        \"        if (isWebPlaybackActive() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED)) restoreWebPlayback();\\n        syncPlaybackState();\",\n        \"        if (isWebPlaybackActive() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED)) restoreWebPlayback();\\n        checkPlaybackNetworkGeneration();\\n        onPlaybackBindingReady();\\n        syncPlaybackState();\"\n      ],\n      [\n        \"    protected void onResume() {\\n        super.onResume();\\n        claimBinding();\",\n        \"    protected void onResume() {\\n        super.onResume();\\n        playbackRecoveryResumed = true;\\n        com.fingmi.tvrecovery.TvNetworkLifecycle.addGenerationListener(playbackNetworkListener);\\n        claimBinding();\"\n      ],\n      [\n        \"        if (!isWebPlaybackActive()) {\\n            resumePlayback();\",\n        \"        if (!isWebPlaybackActive()) {\\n            checkPlaybackNetworkGeneration();\\n            resumePlayback();\"\n      ],\n      [\n        \"    protected void onPause() {\\n        if (webView != null\",\n        \"    public void onWindowFocusChanged(boolean hasFocus) {\\n        super.onWindowFocusChanged(hasFocus);\\n        if (hasFocus) checkPlaybackNetworkGeneration();\\n    }\\n\\n    @Override\\n    protected void onPause() {\\n        playbackRecoveryResumed = false;\\n        com.fingmi.tvrecovery.TvNetworkLifecycle.removeGenerationListener(playbackNetworkListener);\\n        if (webView != null\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n\",\n        \"    protected void onDestroy() {\\n        playbackRecoveryResumed = false;\\n        com.fingmi.tvrecovery.TvNetworkLifecycle.removeGenerationListener(playbackNetworkListener);\\n\"\n      ]\n    ]\n  },\n  \"app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java\": {\n    \"base\": \"66b48af56219dbf8d1ace9eed7e765afe29f15ba\",\n    \"edits\": [\n      [\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                if (resources != null && !isNativePlaybackCurrent()) {\\n                    mXray.stop(false);\\n                    return;\\n                }\\n                if (!isBindingOwner()) return;\\n                if (resources != null) {\\n                    if (mViewModel != null) mViewModel.cancelXrayTransitionRequests();\\n                    Source.get().stop();\\n                    OkHttp.cancelAll();\\n                    if (mVod != null) mVod.clearPreloadForXray();\\n                    clearArtworkTarget();\\n                }\\n                if (isBindingOwner()) {\\n                    clearPlaybackDanmakuSource();\\n                    player().setPlaybackProxy(resources, preserve);\\n                    updatePlaybackDanmakuClient();\\n                }\\n            }\\n\",\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                queueDeferredXrayProxy(resources, preserve, false);\\n            }\\n\"\n      ],\n      [\n        \"            @Override public void onProxyError() {\\n                if (!isBindingOwner()) return;\\n                mXrayProxyFailed = player().hasXraySession();\\n                if (!mXrayProxyFailed) return;\\n                clearPlaybackDanmakuSource();\\n                player().clearPlaybackProxyPreservingState();\\n                updatePlaybackDanmakuClient();\\n            }\",\n        \"            @Override public void onProxyError() {\\n                queueDeferredXrayProxy(null, false, true);\\n            }\"\n      ],\n      [\n        \"    private XrayPlaybackSession mXray;\",\n        \"    private XrayPlaybackSession mXray;\\n    private boolean mXrayOutputSuspended;\\n    private XrayHttpClient deferredXrayProxy;\\n    private boolean deferredXrayPreserve;\\n    private boolean deferredXrayPending;\\n    private boolean deferredXrayError;\\n    private boolean deferredXrayApplying;\\n    private long deferredXraySerial;\"\n      ],\n      [\n        \"        boolean preservePlayback = !isFinishing()\\n                && !PlayerSetting.isBackgroundOff()\\n                && isNativePlaybackCurrent()\\n                && player().hasPlaySpec();\\n        if (mXray != null) mXray.stop(preservePlayback);\",\n        \"        mXrayOutputSuspended = !isFinishing() && PlayerSetting.isBackgroundOff()\\n                && !isInPictureInPictureMode();\\n        if (isFinishing() && mXray != null) {\\n            retireDeferredXrayProxy();\\n            mXray.stop(false);\\n        }\\n        // Common PlaybackActivity pauses only the owned output; keep Core and snapshot.\"\n      ],\n      [\n        \"    @Override\\n    protected void onStart() {\",\n        \"    private void applyXrayProxyChanged(XrayHttpClient resources, boolean preserve, long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        if (resources != null && !isNativePlaybackCurrent()) {\\n            mXray.stop(false);\\n            return;\\n        }\\n        if (resources != null) {\\n            if (mViewModel != null) mViewModel.cancelXrayTransitionRequests();\\n            Source.get().stop();\\n            OkHttp.cancelAll();\\n            if (mVod != null) mVod.clearPreloadForXray();\\n            clearArtworkTarget();\\n        }\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().setPlaybackProxy(resources, preserve);\\n        if (finishDeferredXrayProxy(serial)) updatePlaybackDanmakuClient();\\n    }\\n\\n    private void applyDeferredXrayProxyError(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        mXrayProxyFailed = player().hasXraySession();\\n        if (!mXrayProxyFailed) {\\n            finishDeferredXrayProxy(serial);\\n            return;\\n        }\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().clearPlaybackProxyPreservingState();\\n        if (finishDeferredXrayProxy(serial)) updatePlaybackDanmakuClient();\\n    }\\n\\n    @Override\\n    protected void onPlaybackBindingReady() {\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    private void queueDeferredXrayProxy(XrayHttpClient resources, boolean preserve, boolean error) {\\n        deferredXrayProxy = resources;\\n        deferredXrayPreserve = preserve;\\n        deferredXrayError = error;\\n        deferredXrayPending = true;\\n        ++deferredXraySerial;\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    private boolean isDeferredXrayCurrent(long serial) {\\n        return deferredXrayPending && deferredXraySerial == serial && !isDestroyed()\\n                && service() != null && isBindingOwner()\\n                && (deferredXrayProxy == null || (!isFinishing() && !mXrayOutputSuspended\\n                    && mXray != null && mXray.resources() == deferredXrayProxy));\\n    }\\n\\n    private boolean finishDeferredXrayProxy(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return false;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n        return true;\\n    }\\n\\n    private void retireDeferredXrayProxy() {\\n        ++deferredXraySerial;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n    }\\n\\n    private void restoreDeferredXrayProxy() {\\n        if (deferredXrayApplying) return;\\n        deferredXrayApplying = true;\\n        try {\\n            while (deferredXrayPending) {\\n                long serial = deferredXraySerial;\\n                if (!isDeferredXrayCurrent(serial)) return;\\n                if (deferredXrayError) applyDeferredXrayProxyError(serial);\\n                else applyXrayProxyChanged(deferredXrayProxy, deferredXrayPreserve, serial);\\n                // A synchronous callback can replace the event while delivery is\\n                // active. Never clear that newer event or resume over it.\\n                if (!deferredXrayPending || deferredXraySerial == serial) return;\\n            }\\n        } finally {\\n            deferredXrayApplying = false;\\n        }\\n    }\\n\\n    @Override\\n    protected void onResume() {\\n        super.onResume();\\n        mXrayOutputSuspended = false;\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    @Override\\n    protected void onStart() {\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n        mInput.cancelSeek();\",\n        \"    protected void onDestroy() {\\n        retireDeferredXrayProxy();\\n        mXrayOutputSuspended = true;\\n        mInput.cancelSeek();\"\n      ],\n      [\n        \"        mVod.onPlaybackServiceReady();\",\n        \"        restoreDeferredXrayProxy();\\n        mVod.onPlaybackServiceReady();\"\n      ]\n    ]\n  },\n  \"app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java\": {\n    \"base\": \"6ac3d00e5e5bc34a5304757e19dc6b75baec6d5c\",\n    \"edits\": [\n      [\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                if (!isBindingOwner()) {\\n                    if (resources != null) mXray.stop(false);\\n                    return;\\n                }\\n                boolean refreshMetadata = resources != null || mXrayRefreshMetadataOnDetach;\\n                mXrayRefreshMetadataOnDetach = false;\\n                cancelXrayMetadataRequests();\\n                // Pending channel resolution clears the old playback key.\\n                // The actual binding owner still owns the pending proxy.\\n                if (service() != null && isBindingOwner()) {\\n                    clearPlaybackDanmakuSource();\\n                    player().setPlaybackProxy(resources, preserve);\\n                    updatePlaybackDanmakuClient();\\n                }\\n                if (isFinishing() || isDestroyed()) return;\\n                if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(resources != null || isAutoXrayWaiting());\\n                setWidgetLogoSuppressed(resources != null || isAutoXrayWaiting());\\n                if (mChannel != null) {\\n                    setArtwork();\\n                    if (refreshMetadata) refreshXrayAwareMetadata();\\n                }\\n            }\\n\",\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                queueDeferredXrayProxy(resources, preserve, false);\\n            }\\n\"\n      ],\n      [\n        \"            @Override public void onProxyError() {\\n                if (!isBindingOwner()) return;\\n                mXrayRefreshMetadataOnDetach = false;\\n                cancelXrayMetadataRequests();\\n                if (service() != null && isBindingOwner()) {\\n                    clearPlaybackDanmakuSource();\\n                    player().clearPlaybackProxyPreservingState();\\n                    updatePlaybackDanmakuClient();\\n                }\\n                if (isFinishing() || isDestroyed()) return;\\n                if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(isAutoXrayWaiting());\\n                setWidgetLogoSuppressed(isAutoXrayWaiting());\\n                if (mChannel != null) {\\n                    setArtwork();\\n                    refreshXrayAwareMetadata();\\n                }\\n            }\",\n        \"            @Override public void onProxyError() {\\n                queueDeferredXrayProxy(null, false, true);\\n            }\"\n      ],\n      [\n        \"    private XrayPlaybackSession mXray;\",\n        \"    private XrayPlaybackSession mXray;\\n    private boolean mXrayOutputSuspended;\\n    private XrayHttpClient deferredXrayProxy;\\n    private boolean deferredXrayPreserve;\\n    private boolean deferredXrayPending;\\n    private boolean deferredXrayError;\\n    private boolean deferredXrayApplying;\\n    private long deferredXraySerial;\"\n      ],\n      [\n        \"        mLive.onPlaybackServiceReady();\\n        if (isBindingOwner()) mLiveAuto.resume(mXray);\",\n        \"        restoreDeferredXrayProxy();\\n        mLive.onPlaybackServiceReady();\\n        resumeDeferredLivePlayback();\"\n      ],\n      [\n        \"                    if (mXrayPendingChannelResume) {\",\n        \"                    if (mXrayPendingChannelResume && !mXrayOutputSuspended && !deferredXrayPending) {\"\n      ],\n      [\n        \"        super.onStart();\\n        if (isBindingOwner()) mLiveAuto.resume(mXray);\\n        mClock.stop().start();\",\n        \"        super.onStart();\\n        mClock.stop().start();\"\n      ],\n      [\n        \"        if (isBindingOwner()) mLiveAuto.resume(mXray);\\n    }\\n\\n    @Override\\n    protected void onStop() {\",\n        \"        mXrayOutputSuspended = false;\\n        restoreDeferredXrayProxy();\\n        resumeDeferredLivePlayback();\\n    }\\n\\n    private void resumeDeferredLivePlayback() {\\n        if (mXrayOutputSuspended || deferredXrayPending || service() == null\\n                || !isBindingOwner() || mXray == null || isFinishing() || isDestroyed()) return;\\n        if (mXrayPendingChannelResume && mXray.state() == XraySessionListener.RUNNING) {\\n            mXrayPendingChannelResume = false;\\n            mLive.resumeChannelAfterXrayStart();\\n        }\\n        mLiveAuto.resume(mXray);\\n    }\\n\\n    @Override\\n    protected void onStop() {\"\n      ],\n      [\n        \"        boolean preservePlayback = !isFinishing()\\n                && !PlayerSetting.isBackgroundOff()\\n                && hasNativePlaybackSession();\\n        mLiveAuto.suspend(!isFinishing() && isBindingOwner() && !hasNativePlaybackSession());\\n        mXrayPendingChannelResume = false;\\n        mXrayStartedFromExistingPlayback = false;\\n        mXrayRefreshMetadataOnDetach = false;\\n        if (mXray != null) mXray.stop(preservePlayback);\",\n        \"        mXrayOutputSuspended = !isFinishing() && PlayerSetting.isBackgroundOff()\\n                && !isInPictureInPictureMode();\\n        if (isFinishing()) {\\n            mLiveAuto.suspend(false);\\n            retireDeferredXrayProxy();\\n            mXrayPendingChannelResume = false;\\n            mXrayStartedFromExistingPlayback = false;\\n            mXrayRefreshMetadataOnDetach = false;\\n            if (mXray != null) mXray.stop(false);\\n        } else if (mXrayOutputSuspended) {\\n            mLiveAuto.suspend(true);\\n        }\\n        // Common PlaybackActivity pauses only the owned output; keep Core and snapshot.\"\n      ],\n      [\n        \"    @Override\\n    protected void onStart() {\",\n        \"    private void applyXrayProxyChanged(XrayHttpClient resources, boolean preserve, long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        boolean refreshMetadata = resources != null || mXrayRefreshMetadataOnDetach;\\n        cancelXrayMetadataRequests();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().setPlaybackProxy(resources, preserve);\\n        if (!finishDeferredXrayProxy(serial)) return;\\n        mXrayRefreshMetadataOnDetach = false;\\n        updatePlaybackDanmakuClient();\\n        if (isFinishing() || isDestroyed() || deferredXrayPending || deferredXraySerial != serial) return;\\n        if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(resources != null || isAutoXrayWaiting());\\n        setWidgetLogoSuppressed(resources != null || isAutoXrayWaiting());\\n        if (mChannel != null) {\\n            setArtwork();\\n            if (refreshMetadata) refreshXrayAwareMetadata();\\n        }\\n    }\\n\\n    private void applyDeferredXrayProxyError(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        cancelXrayMetadataRequests();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().clearPlaybackProxyPreservingState();\\n        if (!finishDeferredXrayProxy(serial)) return;\\n        mXrayRefreshMetadataOnDetach = false;\\n        updatePlaybackDanmakuClient();\\n        if (isFinishing() || isDestroyed() || deferredXrayPending || deferredXraySerial != serial) return;\\n        if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(isAutoXrayWaiting());\\n        setWidgetLogoSuppressed(isAutoXrayWaiting());\\n        if (mChannel != null) {\\n            setArtwork();\\n            refreshXrayAwareMetadata();\\n        }\\n    }\\n\\n    @Override\\n    protected void onPlaybackBindingReady() {\\n        boolean hadPending = deferredXrayPending;\\n        restoreDeferredXrayProxy();\\n        if (hadPending && !deferredXrayPending) resumeDeferredLivePlayback();\\n    }\\n\\n    private void queueDeferredXrayProxy(XrayHttpClient resources, boolean preserve, boolean error) {\\n        deferredXrayProxy = resources;\\n        deferredXrayPreserve = preserve;\\n        deferredXrayError = error;\\n        deferredXrayPending = true;\\n        ++deferredXraySerial;\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    private boolean isDeferredXrayCurrent(long serial) {\\n        return deferredXrayPending && deferredXraySerial == serial && !isDestroyed()\\n                && service() != null && isBindingOwner()\\n                && (deferredXrayProxy == null || (!isFinishing() && !mXrayOutputSuspended\\n                    && mXray != null && mXray.resources() == deferredXrayProxy));\\n    }\\n\\n    private boolean finishDeferredXrayProxy(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return false;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n        return true;\\n    }\\n\\n    private void retireDeferredXrayProxy() {\\n        ++deferredXraySerial;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n    }\\n\\n    private void restoreDeferredXrayProxy() {\\n        if (deferredXrayApplying) return;\\n        deferredXrayApplying = true;\\n        try {\\n            while (deferredXrayPending) {\\n                long serial = deferredXraySerial;\\n                if (!isDeferredXrayCurrent(serial)) return;\\n                if (deferredXrayError) applyDeferredXrayProxyError(serial);\\n                else applyXrayProxyChanged(deferredXrayProxy, deferredXrayPreserve, serial);\\n                // A synchronous callback can replace the event while delivery is\\n                // active. Never clear that newer event or resume over it.\\n                if (!deferredXrayPending || deferredXraySerial == serial) return;\\n            }\\n        } finally {\\n            deferredXrayApplying = false;\\n        }\\n    }\\n\\n    @Override\\n    protected void onStart() {\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n        mInput.cancelSeek();\",\n        \"    protected void onDestroy() {\\n        retireDeferredXrayProxy();\\n        mXrayOutputSuspended = true;\\n        mInput.cancelSeek();\"\n      ],\n      [\n        \"                    mLiveAuto.proxyReady();\",\n        \"                    if (!mXrayOutputSuspended && !deferredXrayPending) mLiveAuto.proxyReady();\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/api/loader/BaseLoader.java\": {\n    \"base\": \"9c2f598f91431cccf7de200c05f8473b8fc7e58f\",\n    \"edits\": [\n      [\n        \"    private final Executor clearExecutor = MoreExecutors.newSequentialExecutor(Task.executor());\",\n        \"    private final Executor clearExecutor = MoreExecutors.newSequentialExecutor(Task.executor());\\n    // Owned exclusively by the sequential clear executor.\\n    private final List<SpiderLoader> pendingRecoveryClears = new ArrayList<>();\\n    private boolean recoveryRetryScheduled;\\n    private long recoveryRetryDelay = 2_000L;\"\n      ],\n      [\n        \"        clear(false, onComplete);\",\n        \"        clear(false, onComplete, null, null);\"\n      ],\n      [\n        \"        clear(true, null);\",\n        \"        clear(true, null, null, null);\"\n      ],\n      [\n        \"    private void clear(boolean exiting, Runnable onComplete) {\",\n        \"    public void clearForNetworkRecovery(Runnable done, Runnable failed, Runnable deferred, boolean retry) {\\n        if (retry) {\\n            synchronized (this) {\\n                clearExecutor.execute(() -> finishRecoveryClear(List.of(), done, failed, deferred));\\n            }\\n        } else {\\n            clear(false, done, failed, deferred);\\n        }\\n    }\\n\\n    // The retry has no Home callback: only the original, generation-bound\\n    // attempt may refresh. Keep unfinished detached loaders until they retire.\\n    private void scheduleRecoveryRetry() {\\n        if (recoveryRetryScheduled || pendingRecoveryClears.isEmpty()) return;\\n        recoveryRetryScheduled = true;\\n        long delay = recoveryRetryDelay;\\n        recoveryRetryDelay = Math.min(30_000L, delay * 2);\\n        App.post(() -> clearExecutor.execute(() -> {\\n            recoveryRetryScheduled = false;\\n            if (!pendingRecoveryClears.isEmpty()) finishRecoveryClear(List.of(), null, null, null);\\n        }), delay);\\n    }\\n\\n    private void finishRecoveryClear(List<SpiderLoader> previous, Runnable done, Runnable failed, Runnable deferred) {\\n        List<SpiderLoader> targets = new ArrayList<>(pendingRecoveryClears);\\n        for (SpiderLoader loader : previous) {\\n            if (!targets.contains(loader)) targets.add(loader);\\n        }\\n        pendingRecoveryClears.clear();\\n        long deadline = System.nanoTime() + java.util.concurrent.TimeUnit.SECONDS.toNanos(2);\\n        boolean unfinished = false;\\n        for (SpiderLoader loader : targets) {\\n            try {\\n                loader.clearForNetworkRecovery(deadline);\\n            } catch (SpiderLoader.RecoveryPending pending) {\\n                pendingRecoveryClears.add(loader);\\n                unfinished = true;\\n            } catch (RuntimeException | Error failure) {\\n                pendingRecoveryClears.add(loader);\\n            }\\n        }\\n        if (pendingRecoveryClears.isEmpty()) {\\n            recoveryRetryDelay = 2_000L;\\n            if (done != null) App.post(done);\\n        } else if (unfinished || done == null) {\\n            // Old loader objects were already detached in clear(). A stuck\\n            // source must not hold all new sources hostage. This is deferred\\n            // retirement, not successful cleanup; retries cannot refresh Home.\\n            scheduleRecoveryRetry();\\n            if (deferred != null) App.post(deferred);\\n        } else {\\n            App.post(failed);\\n        }\\n    }\\n\\n    private void clear(boolean exiting, Runnable onComplete, Runnable onFailure, Runnable onDeferred) {\"\n      ],\n      [\n        \"                try {\\n                    clearLoaders(previous, retired);\\n                } finally {\\n                    if (onComplete != null) App.post(onComplete);\\n                }\",\n        \"                if (onFailure != null) {\\n                    finishRecoveryClear(previous, onComplete, onFailure, onDeferred);\\n                    return;\\n                }\\n                try {\\n                    clearLoaders(previous, retired);\\n                    if (onComplete != null) App.post(onComplete);\\n                } finally {\\n                    if (exiting) scheduleRecoveryRetry();\\n                }\"\n      ]\n    ]\n  },\n  \"tv-recovery/src/main/java/com/fingmi/tvrecovery/TvNetworkLifecycle.java\": {\n    \"base\": \"97a04e5cad533cd5d2b94a4a64c5fdaf500ada1a\",\n    \"edits\": [\n      [\n        \"import android.os.Bundle;\",\n        \"import android.os.Bundle;\\nimport android.os.Handler;\\nimport android.os.Looper;\\nimport android.net.ConnectivityManager;\\nimport android.net.Network;\\nimport android.net.LinkProperties;\\nimport android.net.LinkAddress;\\nimport android.net.RouteInfo;\\nimport android.os.PowerManager;\\nimport java.net.Inet4Address;\\nimport java.net.Inet6Address;\\nimport java.net.InetAddress;\"\n      ],\n      [\n        \"import java.util.Set;\",\n        \"import java.util.Set;\\nimport java.util.ArrayList;\\nimport java.util.List;\\nimport java.util.TreeSet;\\nimport java.util.Arrays;\"\n      ],\n      [\n        \" * A generation advances only when the app returns from a real background /\\n * screen-off interval.\",\n        \" * A generation advances on a real background / screen-off return or a\\n * foreground change of the default network.\"\n      ],\n      [\n        \"    private long generation;\",\n        \"    private final DefaultNetworkChange defaultNetworkChange = new DefaultNetworkChange();\\n    private final Set<Runnable> generationListeners = Collections.newSetFromMap(new IdentityHashMap<>());\\n    private final Set<Activity> resumedActivities = Collections.newSetFromMap(new IdentityHashMap<>());\\n    private final PowerManager powerManager;\\n    private ConnectivityManager connectivityManager;\\n    private long generation;\"\n      ],\n      [\n        \"        application.registerReceiver(screenReceiver, filter);\",\n        \"        application.registerReceiver(screenReceiver, filter);\\n        observeDefaultNetwork(application);\"\n      ],\n      [\n        \"    public static long generation() {\",\n        \"    private void observeDefaultNetwork(Application application) {\\n        ConnectivityManager connectivity = (ConnectivityManager) application.getSystemService(Context.CONNECTIVITY_SERVICE);\\n        if (connectivity == null) return;\\n        connectivityManager = connectivity;\\n        Handler main = new Handler(Looper.getMainLooper());\\n        // One bounded coalescing window for related available/lost/link\\n        // callbacks. Sample the actual current default on the main thread.\\n        boolean[] scheduled = {false};\\n        Runnable sample = () -> {\\n            scheduled[0] = false;\\n            sampleDefaultNetwork(connectivity);\\n        };\\n        Runnable signal = () -> main.post(() -> {\\n            if (scheduled[0]) return;\\n            scheduled[0] = true;\\n            main.postDelayed(sample, 300L);\\n        });\\n        try {\\n            sampleDefaultNetwork(connectivity);\\n            connectivity.registerDefaultNetworkCallback(new ConnectivityManager.NetworkCallback() {\\n                @Override public void onAvailable(@NonNull Network network) { signal.run(); }\\n                @Override public void onLost(@NonNull Network network) { signal.run(); }\\n                @Override public void onLinkPropertiesChanged(@NonNull Network network, @NonNull LinkProperties properties) {\\n                    signal.run();\\n                }\\n            });\\n        } catch (SecurityException ignored) {\\n            // The existing foreground/screen recovery remains available.\\n        }\\n    }\\n\\n    private void sampleDefaultNetwork(ConnectivityManager connectivity) {\\n        Object signature;\\n        try {\\n            Network network = connectivity.getActiveNetwork();\\n            LinkProperties properties = network == null ? null : connectivity.getLinkProperties(network);\\n            // Do not mistake an incomplete first LinkProperties sample for a\\n            // real DNS/route change. A later link callback supplies it.\\n            if (network != null && properties == null) return;\\n            signature = networkSignature(network, properties);\\n        } catch (SecurityException ignored) {\\n            return;\\n        }\\n        synchronized (this) {\\n            if (!defaultNetworkChange.observe(signature, !startedActivities.isEmpty() && !backgroundPending)) return;\\n            generation++;\\n        }\\n        notifyGenerationListeners();\\n    }\\n\\n    private static Object networkSignature(Network network, LinkProperties properties) {\\n        if (network == null || properties == null) return null;\\n        List<String> dns = new ArrayList<>();\\n        for (InetAddress address : properties.getDnsServers()) dns.add(address.getHostAddress());\\n        Set<String> families = new TreeSet<>();\\n        for (LinkAddress link : properties.getLinkAddresses()) {\\n            InetAddress address = link.getAddress();\\n            if (address.isAnyLocalAddress() || address.isLoopbackAddress()\\n                    || address.isLinkLocalAddress() || address.isMulticastAddress()) continue;\\n            if (address instanceof Inet4Address) families.add(\\\"IPv4\\\");\\n            else if (address instanceof Inet6Address) families.add(\\\"IPv6\\\");\\n        }\\n        Set<String> defaults = new TreeSet<>();\\n        for (RouteInfo route : properties.getRoutes()) {\\n            if (!route.isDefaultRoute()) continue;\\n            InetAddress gateway = route.getGateway();\\n            defaults.add(route.getDestination().getAddress().getHostAddress() + \\\"/0|\\\"\\n                    + (gateway == null ? \\\"\\\" : gateway.getHostAddress()) + \\\"|\\\" + route.getInterface());\\n        }\\n        // Ignore MTU, non-default routes, address churn within the same\\n        // usable family and other unrelated LinkProperties fields.\\n        return Arrays.asList(network, dns, families, defaults);\\n    }\\n\\n    /** Called by main-thread Home and playback lifecycle owners. */\\n    public static void addGenerationListener(Runnable listener) {\\n        TvNetworkLifecycle current = instance;\\n        if (current != null) synchronized (current) { current.generationListeners.add(listener); }\\n    }\\n\\n    public static void removeGenerationListener(Runnable listener) {\\n        TvNetworkLifecycle current = instance;\\n        if (current != null) synchronized (current) { current.generationListeners.remove(listener); }\\n    }\\n\\n    private void notifyGenerationListeners() {\\n        List<Runnable> listeners;\\n        synchronized (this) { listeners = new ArrayList<>(generationListeners); }\\n        for (Runnable listener : listeners) {\\n            synchronized (this) { if (!generationListeners.contains(listener)) continue; }\\n            listener.run();\\n        }\\n    }\\n\\n    public static long generation() {\"\n      ],\n      [\n        \"            backgroundPending = false;\\n            generation++;\\n        }\\n    }\",\n        \"            backgroundPending = false;\\n            generation++;\\n        }\\n        notifyGenerationListeners();\\n    }\"\n      ],\n      [\n        \"        this.renderer = renderer;\\n        this.screenReceiver = new BroadcastReceiver() {\",\n        \"        this.renderer = renderer;\\n        this.powerManager = (PowerManager) application.getSystemService(Context.POWER_SERVICE);\\n        this.screenReceiver = new BroadcastReceiver() {\"\n      ],\n      [\n        \"                    if (hasStartedActivities) enterForegroundGeneration();\",\n        \"                    if (hasStartedActivities) enterForegroundGeneration();\\n                    startRendererIfNeeded();\"\n      ],\n      [\n        \"    private void enterForegroundGeneration() {\\n        synchronized (this) {\",\n        \"    private void enterForegroundGeneration() {\\n        // A pending screen/background wake owns the generation. Baseline any\\n        // default-network changes made while hidden before reopening it.\\n        boolean pending;\\n        synchronized (this) { pending = backgroundPending; }\\n        if (pending && connectivityManager != null) sampleDefaultNetwork(connectivityManager);\\n        synchronized (this) {\"\n      ],\n      [\n        \"    public void onActivityResumed(@NonNull Activity activity) {\\n        startRendererIfNeeded();\\n    }\",\n        \"    public void onActivityResumed(@NonNull Activity activity) {\\n        synchronized (this) { resumedActivities.add(activity); }\\n        if (powerManager != null && powerManager.isInteractive()) enterForegroundGeneration();\\n        startRendererIfNeeded();\\n    }\"\n      ],\n      [\n        \"            if (startedActivities.isEmpty() || backgroundPending) return;\",\n        \"            if (startedActivities.isEmpty() || resumedActivities.isEmpty() || backgroundPending\\n                    || powerManager == null || !powerManager.isInteractive()) return;\"\n      ],\n      [\n        \"            if (!startedActivities.remove(activity)) return;\",\n        \"            resumedActivities.remove(activity);\\n            if (!startedActivities.remove(activity)) return;\"\n      ],\n      [\n        \"    public void onActivityPaused(@NonNull Activity activity) {\\n    }\",\n        \"    public void onActivityPaused(@NonNull Activity activity) {\\n        synchronized (this) { resumedActivities.remove(activity); }\\n    }\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/api/loader/SpiderLoader.java\": {\n    \"base\": \"14903668e04c0c2ede7b04185a7d772be121898c\",\n    \"edits\": [\n      [\n        \"import java.util.ArrayList;\",\n        \"import java.util.ArrayList;\\nimport java.util.Collections;\\nimport java.util.IdentityHashMap;\\nimport java.util.Set;\"\n      ],\n      [\n        \"    private boolean destroyed;\",\n        \"    private boolean destroyed;\\n    // Only the serialized recovery clear retries failed targets. Late creation\\n    // records its own retirement result under the loader monitor.\\n    private final Set<Spider> failedCloses = Collections.newSetFromMap(new IdentityHashMap<>());\\n    private boolean referencesPending;\\n    private int creating;\\n    private static final java.util.concurrent.Executor RECOVERY_WORKERS =\\n            new java.util.concurrent.ThreadPoolExecutor(0, 8, 30L, java.util.concurrent.TimeUnit.SECONDS,\\n                    new java.util.concurrent.SynchronousQueue<>(), action -> {\\n                        Thread thread = new Thread(action, \\\"crawler-recovery-close\\\");\\n                        thread.setDaemon(true);\\n                        return thread;\\n                    });\\n    private final Map<Spider, FutureTask<Throwable>> recoveryCloses = new IdentityHashMap<>();\\n    private FutureTask<Throwable> recoveryReferences;\\n    private boolean destroyAfterRecovery;\\n\\n    static final class RecoveryPending extends IllegalStateException {\\n        RecoveryPending() { super(\\\"Crawler retirement still pending\\\"); }\\n    }\"\n      ],\n      [\n        \"    public final void clear() {\\n        throwFailure(closeLoader());\\n    }\",\n        \"    public final void clear() {\\n        throwFailure(closeLoader(false));\\n    }\\n\\n    final void clearForNetworkRecovery() {\\n        clearForNetworkRecovery(System.nanoTime() + java.util.concurrent.TimeUnit.SECONDS.toNanos(2));\\n    }\\n\\n    final void clearForNetworkRecovery(long deadline) {\\n        throwFailure(closeLoader(true, deadline));\\n    }\"\n      ],\n      [\n        \"        Throwable failure = closeLoader();\",\n        \"        // Ordinary exit must not destroy an object whose recovery close is\\n        // still executing. The same retired loader remains queued for retry.\\n        synchronized (this) {\\n            if (!recoveryCloses.isEmpty() || recoveryReferences != null) {\\n                destroyAfterRecovery = true;\\n                return;\\n            }\\n        }\\n        Throwable failure = closeLoader(false);\"\n      ],\n      [\n        \"            active = new ArrayList<>(spiders.values());\\n            spiders.clear();\",\n        \"            Set<Spider> retained = Collections.newSetFromMap(new IdentityHashMap<>());\\n            retained.addAll(spiders.values());\\n            retained.addAll(failedCloses);\\n            active = new ArrayList<>(retained);\\n            spiders.clear();\\n            failedCloses.clear();\"\n      ],\n      [\n        \"    private Throwable closeLoader() {\\n        List<FutureTask<Spider>> pending;\\n        List<Spider> active;\\n        synchronized (this) {\\n            if (closed) return null;\\n            closed = true;\\n            pending = new ArrayList<>(loading.values());\\n            active = new ArrayList<>(spiders.values());\\n            loading.clear();\\n        }\\n        for (FutureTask<Spider> task : pending) task.cancel(true);\\n        Throwable failure = null;\\n        for (Spider spider : active) failure = closeSpider(spider, failure);\\n        return clearReferences(failure);\\n    }\",\n        \"    private Throwable closeLoader(boolean recovery) {\\n        return closeLoader(recovery, System.nanoTime() + java.util.concurrent.TimeUnit.SECONDS.toNanos(2));\\n    }\\n\\n    private Throwable closeLoader(boolean recovery, long deadline) {\\n        List<FutureTask<Spider>> pending;\\n        List<Spider> active;\\n        synchronized (this) {\\n            if (closed) {\\n                if (!recovery) return null; // retain ordinary upstream clear/destroy behavior\\n                pending = List.of();\\n                active = new ArrayList<>(failedCloses);\\n            } else {\\n                closed = true;\\n                pending = new ArrayList<>(loading.values());\\n                active = new ArrayList<>(spiders.values());\\n                loading.clear();\\n                referencesPending = true;\\n            }\\n            failedCloses.clear();\\n        }\\n        for (FutureTask<Spider> task : pending) task.cancel(true);\\n        if (recovery) return closeRecovery(active, deadline);\\n        Throwable failure = null;\\n        for (Spider spider : active) {\\n            Throwable issue = closeSpider(spider, null);\\n            if (issue != null) {\\n                synchronized (this) { failedCloses.add(spider); }\\n                failure = mergeFailure(failure, issue);\\n            }\\n        }\\n        synchronized (this) {\\n            if (!referencesPending) return failure;\\n        }\\n        Throwable issue = clearReferences(null);\\n        if (issue == null) synchronized (this) { referencesPending = false; }\\n        return mergeFailure(failure, issue);\\n    }\\n\\n    private Throwable closeRecovery(List<Spider> active, long deadline) {\\n        synchronized (this) {\\n            for (Spider spider : active) {\\n                if (recoveryCloses.containsKey(spider)) continue;\\n                FutureTask<Throwable> task = new FutureTask<>(() -> closeSpider(spider, null));\\n                recoveryCloses.put(spider, task);\\n                try {\\n                    RECOVERY_WORKERS.execute(task);\\n                } catch (java.util.concurrent.RejectedExecutionException busy) {\\n                    recoveryCloses.remove(spider);\\n                    failedCloses.add(spider);\\n                }\\n            }\\n        }\\n        Map<Spider, FutureTask<Throwable>> attempts;\\n        synchronized (this) { attempts = new IdentityHashMap<>(recoveryCloses); }\\n        Throwable failure = null;\\n        // All available workers are launched before waiting for any one\\n        // Spider. Even after the common deadline, collect completed peers.\\n        for (Map.Entry<Spider, FutureTask<Throwable>> entry : attempts.entrySet()) {\\n            Throwable issue;\\n            try {\\n                issue = awaitRecovery(entry.getValue(), deadline);\\n            } catch (java.util.concurrent.TimeoutException pending) {\\n                continue; // Keep the running future; never submit another close.\\n            } catch (InterruptedException interrupted) {\\n                Thread.currentThread().interrupt();\\n                return new RecoveryPending();\\n            } catch (ExecutionException error) {\\n                issue = error.getCause();\\n            }\\n            synchronized (this) {\\n                recoveryCloses.remove(entry.getKey());\\n                if (issue != null) failedCloses.add(entry.getKey());\\n            }\\n            failure = mergeFailure(failure, issue);\\n        }\\n        FutureTask<Throwable> references;\\n        synchronized (this) {\\n            // A cancelled factory can still be retiring. Never clear runtime\\n            // references while a source or its factory remains in flight.\\n            if (creating != 0 || !recoveryCloses.isEmpty()) return new RecoveryPending();\\n            if (!failedCloses.isEmpty()) return failure != null ? failure : new RecoveryPending();\\n            if (!referencesPending) return failure;\\n            if (recoveryReferences == null) {\\n                recoveryReferences = new FutureTask<>(() -> clearReferences(null));\\n                try {\\n                    RECOVERY_WORKERS.execute(recoveryReferences);\\n                } catch (java.util.concurrent.RejectedExecutionException busy) {\\n                    recoveryReferences = null;\\n                    return new RecoveryPending();\\n                }\\n            }\\n            references = recoveryReferences;\\n        }\\n        Throwable issue;\\n        try {\\n            issue = awaitRecovery(references, deadline);\\n        } catch (java.util.concurrent.TimeoutException pending) {\\n            return new RecoveryPending();\\n        } catch (InterruptedException interrupted) {\\n            Thread.currentThread().interrupt();\\n            return new RecoveryPending();\\n        } catch (ExecutionException error) {\\n            issue = error.getCause();\\n        }\\n        boolean finishDestroy;\\n        synchronized (this) {\\n            recoveryReferences = null;\\n            if (issue == null) referencesPending = false;\\n            finishDestroy = issue == null && destroyAfterRecovery;\\n            if (finishDestroy) destroyAfterRecovery = false;\\n        }\\n        if (finishDestroy) destroy();\\n        return mergeFailure(failure, issue);\\n    }\\n\\n    private static Throwable awaitRecovery(FutureTask<Throwable> task, long deadline)\\n            throws InterruptedException, ExecutionException, java.util.concurrent.TimeoutException {\\n        if (task.isDone()) return task.get();\\n        long remaining = deadline - System.nanoTime();\\n        if (remaining <= 0) throw new java.util.concurrent.TimeoutException();\\n        return task.get(remaining, java.util.concurrent.TimeUnit.NANOSECONDS);\\n    }\\n\\n    private static Throwable mergeFailure(Throwable first, Throwable next) {\\n        if (first == null) return next;\\n        if (next != null && next != first) first.addSuppressed(next);\\n        return first;\\n    }\"\n      ],\n      [\n        \"    private Spider createSpider(String key, Context context, String ext, Callable<Spider> factory) throws Exception {\\n        Spider spider = factory.call();\\n        if (!closed) spider.init(context, ext);\\n        cacheSpider(key, spider);\\n        return spider;\\n    }\",\n        \"    private Spider createSpider(String key, Context context, String ext, Callable<Spider> factory) throws Exception {\\n        synchronized (this) {\\n            checkOpen();\\n            creating++;\\n        }\\n        try {\\n            Spider spider = factory.call();\\n            try {\\n                if (!closed) spider.init(context, ext);\\n            } catch (Exception | Error failure) {\\n                // If init raced retirement, the allocated spider still needs\\n                // the same close/destroy ownership as a late successful init.\\n                if (closed) {\\n                    try { retireSpider(key, spider); }\\n                    catch (CancellationException retired) { failure.addSuppressed(retired); }\\n                } else {\\n                    Throwable cleanup = destroySpider(spider, closeSpider(spider, null));\\n                    if (cleanup != null && cleanup != failure) failure.addSuppressed(cleanup);\\n                }\\n                throw failure;\\n            }\\n            cacheSpider(key, spider);\\n            return spider;\\n        } finally {\\n            synchronized (this) { creating--; }\\n        }\\n    }\"\n      ],\n      [\n        \"            if (!exiting) spiders.put(key, spider);\",\n        \"            if (!exiting) {\\n                spiders.put(key, spider);\\n                if (failure != null) failedCloses.add(spider);\\n            }\"\n      ]\n    ]\n  }\n}")

def require(ok, why):
    if not ok:
        raise RuntimeError('foreground recovery: ' + why)

def apply_edits(text, row, path):
    for before, after in row['edits']:
        require(text.count(before) == 1, 'non-unique source anchor ' + path)
        text = text.replace(before, after)
    return text

def preflight(src):
    for rel, row in ROWS.items():
        path = src / rel
        require(path.is_file() and path.resolve() == path, 'staged source path ' + rel)
        raw = path.read_bytes()
        sha = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        require(sha == row['base'], 'staged source identity ' + rel)
        apply_edits(raw.decode('utf-8'), row, rel)

def apply(src, root):
    preflight(src)
    for rel, row in ROWS.items():
        path = root / rel
        require(path.is_file() and path.resolve() == path, 'late source path ' + rel)
        text = apply_edits(path.read_text(encoding='utf-8'), row, rel)
        path.write_text(text, encoding='utf-8')
    print('PASS_FOREGROUND_RECOVERY_HOST_SOURCE_PROJECTION', len(ROWS), flush=True)


def java_method(text, signature):
    start = text.index(signature)
    brace = text.index('{', start)
    depth = 1
    end = brace + 1
    while depth and end < len(text):
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    require(depth == 0, 'unclosed deferred proxy contract method')
    return text[start:end]


def deferred_proxy_contract():
    # Compile the actual generated activity methods with controlled Java
    # binding/player doubles. The real Android host Javac still runs later.
    for path, row in ROWS.items():
        if not path.endswith(('/VideoActivity.java', '/LiveActivity.java')) or '/leanback/' not in path:
            continue
        projected = '\n'.join(after for _, after in row['edits'])
        fields = next(after for before, after in row['edits'] if before == '    private XrayPlaybackSession mXray;')
        signatures = ('public void onProxyChanged(', 'public void onProxyError(',
                      'private void applyXrayProxyChanged(', 'private void applyDeferredXrayProxyError(',
                      'private void queueDeferredXrayProxy(', 'private boolean isDeferredXrayCurrent(',
                      'private boolean finishDeferredXrayProxy(', 'private void retireDeferredXrayProxy(',
                      'private void restoreDeferredXrayProxy(', 'protected void onPlaybackBindingReady(')
        methods = '\n'.join(java_method(projected, signature) for signature in signatures)
        fixture = r'''
import java.util.*;
public class DeferredProxyContract {
    static class XrayHttpClient { final String name; XrayHttpClient(String n) { name = n; } }
    class XrayPlaybackSession {
        XrayHttpClient current;
        XrayHttpClient resources() { return current; }
        void stop(boolean preserve) { current = null; onProxyChanged(null, preserve); }
    }
    static class Source { static Source get() { return new Source(); } void stop() {} }
    static class OkHttp { static void cancelAll() {} }
    static class VM { void cancelXrayTransitionRequests() {} }
    static class Vod { void clearPreloadForXray() {} }
    static class Adapter { void setXrayLogoSuppressed(boolean b) {} }
    final VM mViewModel = new VM();
    final Vod mVod = new Vod();
    final Adapter mChannelAdapter = new Adapter();
    Object mChannel = new Object();
    boolean mXrayProxyFailed, mXrayRefreshMetadataOnDetach;
    boolean bound, finishing, destroyed, nativeCurrent = true;
    boolean fail, lastPreserve;
    int errorDetaches;
    final Object binding = new Object();
    Object service() { return bound ? binding : null; }
    boolean isBindingOwner() { return bound; }
    boolean isFinishing() { return finishing; }
    boolean isDestroyed() { return destroyed; }
    boolean isNativePlaybackCurrent() { return nativeCurrent; }
    void clearArtworkTarget() {}
    void clearPlaybackDanmakuSource() {}
    void updatePlaybackDanmakuClient() {}
    void cancelXrayMetadataRequests() {}
    boolean isAutoXrayWaiting() { return false; }
    void setWidgetLogoSuppressed(boolean b) {}
    void setArtwork() {}
    void refreshXrayAwareMetadata() {}
    void resumeDeferredLivePlayback() { check(!deferredXrayPending, "resume before proxy delivery"); }
    Runnable duringDelivery;
    final List<String> calls = new ArrayList<>();
    class Player {
        XrayHttpClient current;
        boolean hasXraySession() { return current != null; }
        void setPlaybackProxy(XrayHttpClient next, boolean preserve) {
            if (fail) throw new IllegalStateException("fixture setter failure");
            current = next; lastPreserve = preserve;
            calls.add(next == null ? "null" : next.name);
            if (duringDelivery != null) {
                Runnable callback = duringDelivery; duringDelivery = null; callback.run();
            }
        }
        void clearPlaybackProxyPreservingState() { current = null; ++errorDetaches; }
    }
    final Player engine = new Player();
    Player player() { return engine; }
    static void check(boolean ok, String why) { if (!ok) throw new AssertionError(why); }
    void event(XrayHttpClient next, boolean preserve) {
        mXray.current = next;
        onProxyChanged(next, preserve);
    }
    void test() {
        mXray = new XrayPlaybackSession();
        XrayHttpClient old = new XrayHttpClient("old"), next = new XrayHttpClient("next");
        engine.current = old;
        event(null, true);
        check(deferredXrayPending && deferredXrayProxy == null && calls.isEmpty(), "unbound null lost");
        bound = true; onPlaybackBindingReady();
        check(!deferredXrayPending && engine.current == null && lastPreserve && calls.equals(List.of("null")), "rebind null");
        onPlaybackBindingReady();
        check(calls.size() == 1, "empty replay");
        calls.clear(); engine.current = old; bound = false;
        event(null, false); event(next, true);
        check(deferredXrayPending && deferredXrayProxy == next && calls.isEmpty(), "latest event");
        bound = true; onPlaybackBindingReady();
        check(!deferredXrayPending && calls.equals(List.of("next")) && engine.current == next, "stop then start while unbound");
        calls.clear(); event(null, false); event(old, true);
        check(calls.equals(List.of("null", "old")), "ordered bound stop/start");
        calls.clear(); fail = true;
        try { event(null, false); throw new AssertionError("expected setter failure"); }
        catch (IllegalStateException expected) {}
        check(deferredXrayPending && calls.isEmpty(), "failed setter discarded event");
        fail = false; onPlaybackBindingReady();
        check(!deferredXrayPending && engine.current == null && calls.equals(List.of("null")), "retry after setter failure");
        calls.clear(); duringDelivery = () -> event(next, true);
        event(old, false);
        check(calls.equals(List.of("old", "next")) && !deferredXrayPending && engine.current == next, "reentrant latest event");
        bound = false; mXray.current = null; onProxyError();
        check(deferredXrayPending && deferredXrayError && errorDetaches == 0, "deferred error");
        bound = true; onPlaybackBindingReady();
        check(!deferredXrayPending && errorDetaches == 1 && engine.current == null, "preserving error detach");
        bound = false; event(old, false); retireDeferredXrayProxy();
        bound = true; onPlaybackBindingReady();
        check(!deferredXrayPending && engine.current == null, "retired pending event replay");
    }
    public static void main(String[] args) { new DeferredProxyContract().test(); }
}
'''
        with tempfile.TemporaryDirectory(prefix='foreground-proxy-contract-') as tmp:
            root = Path(tmp)
            source = root / 'DeferredProxyContract.java'
            source.write_text(fixture.rsplit('}', 1)[0] + fields + '\n' + methods + '\n}\n', encoding='utf-8')
            java = Path(os.environ['JAVA_HOME']) / 'bin'
            subprocess.run([str(java / 'javac'), '--release', '17', '-d', str(root), str(source)],
                           check=True, timeout=40)
            subprocess.run([str(java / 'java'), '-ea', '-cp', str(root), 'DeferredProxyContract'],
                           check=True, timeout=20)
        print('PASS_FOREGROUND_DEFERRED_PROXY_REAL_PROJECTED_METHODS', Path(path).name,
              'NULL_REBIND STOP_START RETRY REENTRANT ERROR RETIRE NO_ANDROID', flush=True)


def spider_retry_contract(src):
    # Compile the actual staged upstream SpiderLoader and the exact late
    # projection, using only deterministic crawler/Android boundary doubles.
    rel = 'app/src/main/java/com/fongmi/android/tv/api/loader/SpiderLoader.java'
    original = (src / rel).read_text(encoding='utf-8')
    revised = apply_edits(original, ROWS[rel], rel)
    fixtures = {
        'android/content/Context.java': 'package android.content; public class Context {}',
        'com/fongmi/android/tv/exception/SpiderLoadException.java':
            'package com.fongmi.android.tv.exception; public class SpiderLoadException extends RuntimeException { public SpiderLoadException(Throwable t){super(t);} }',
        'com/github/catvod/crawler/Spider.java':
            'package com.github.catvod.crawler; public class Spider { public void init(android.content.Context c,String ext) throws Exception{} public void close(){} public void destroy(){} }',
        'com/fongmi/android/tv/api/loader/SpiderRetryContract.java': r'''
package com.fongmi.android.tv.api.loader;
import com.github.catvod.crawler.Spider;
import android.content.Context;
import java.util.concurrent.*;

public class SpiderRetryContract {
    static final class Probe extends Spider {
        int closes, destroys; boolean fail;
        public void close(){closes++; if(fail)throw new IllegalStateException("fixture close");}
        public void destroy(){destroys++;}
    }
    static final class Loader extends SpiderLoader {
        int references; boolean failRefs;
        protected void clearReferences(){references++; if(failRefs)throw new IllegalStateException("fixture references");}
        Spider own(String key,Callable<Spider> factory){return load(key,new Context(),"",factory);}
    }
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static void blocked(Loader loader,String why){
        try{loader.clearForNetworkRecovery();}
        catch(IllegalStateException expected){return;}
        throw new AssertionError(why);
    }
    public static void main(String[] args)throws Exception {
        Loader loader=new Loader(); Probe good=new Probe(),bad=new Probe(); bad.fail=true;
        loader.own("good",()->good);loader.own("bad",()->bad);
        blocked(loader,"initial failure accepted");
        check(good.closes==1&&bad.closes==1&&loader.references==0,"initial clear targets");
        blocked(loader,"closed loader falsely succeeded");
        check(good.closes==1&&bad.closes==2,"retry did not target only failed spider");
        bad.fail=false;loader.clearForNetworkRecovery();loader.clearForNetworkRecovery();
        check(good.closes==1&&bad.closes==3&&loader.references==1,"retry did not truly finish once");
        Loader refs=new Loader();refs.failRefs=true;
        blocked(refs,"initial references failure accepted");
        blocked(refs,"failed references falsely succeeded");
        refs.failRefs=false;refs.clearForNetworkRecovery();refs.clearForNetworkRecovery();
        check(refs.references==3,"reference cleanup retry count");
        Loader late=new Loader();Probe delayed=new Probe();delayed.fail=true;
        CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);
        ExecutorService worker=Executors.newSingleThreadExecutor();
        try{
            Future<?> future=worker.submit(()->{
                try{late.own("late",()->{
                    entered.countDown();
                    for(;;){try{release.await();break;}catch(InterruptedException ignored){}}
                    return delayed;
                });}
                catch(CancellationException expected){}
            });
            check(entered.await(5,TimeUnit.SECONDS),"late fixture never entered factory");
            try{blocked(late,"in-flight retirement falsely succeeded");
                check(late.references==0,"in-flight factory lost references");}
            finally{release.countDown();}
            future.get(5,TimeUnit.SECONDS);
            blocked(late,"late failed close falsely succeeded");
            check(delayed.closes==2,"late failed close not retried");
            delayed.fail=false;late.clearForNetworkRecovery();
            check(delayed.closes==3&&late.references==1,"late retirement not completed");
        }finally{release.countDown();worker.shutdownNow();}
        Loader stalled=new Loader(); Probe other=new Probe();
        CountDownLatch closeEntered=new CountDownLatch(1),closeRelease=new CountDownLatch(1);
        java.util.concurrent.atomic.AtomicInteger stuckCloses=new java.util.concurrent.atomic.AtomicInteger();
        Spider stuck=new Spider(){
            @Override public void close(){
                stuckCloses.incrementAndGet(); closeEntered.countDown();
                for(;;){try{closeRelease.await();break;}catch(InterruptedException ignored){}}
            }
        };
        stalled.own("stuck",()->stuck); stalled.own("other",()->other);
        try {
            long start=System.nanoTime();
            try{stalled.clearForNetworkRecovery(start+TimeUnit.MILLISECONDS.toNanos(250));
                throw new AssertionError("stuck close reported success");}
            catch(SpiderLoader.RecoveryPending expected){}
            check(TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-start)<1500,
                  "one Spider blocked bounded clear");
            check(closeEntered.await(1,TimeUnit.SECONDS)&&other.closes==1&&stalled.references==0,
                  "stuck Spider prevented independent peer close");
            try{stalled.clearForNetworkRecovery(System.nanoTime()+TimeUnit.MILLISECONDS.toNanos(50));
                throw new AssertionError("running future reported success");}
            catch(SpiderLoader.RecoveryPending expected){}
            check(stuckCloses.get()==1&&other.closes==1,"duplicate close after timeout");
        }finally{closeRelease.countDown();}
        stalled.clearForNetworkRecovery();
        check(stuckCloses.get()==1&&other.closes==1&&stalled.references==1,
              "late retirement lost or repeated");
        System.out.println("PASS_SPIDER_ACTUAL_PROJECTED_RETRY_AND_LATE_FACTORY JVM_DOUBLES_NO_ANDROID");
    }
}
'''
    }

    def run(text):
        with tempfile.TemporaryDirectory(prefix='spider-retry-contract-') as tmp:
            root = Path(tmp)
            sources = []
            for name, body in {**fixtures, 'com/fongmi/android/tv/api/loader/SpiderLoader.java': text}.items():
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding='utf-8')
                sources.append(str(p))
            java = Path(os.environ['JAVA_HOME']) / 'bin'
            subprocess.run([str(java / 'javac'), '--release', '17', '-d', str(root), *sources],
                           check=True, timeout=40)
            return subprocess.run([str(java / 'java'), '-ea', '-cp', str(root),
                                   'com.fongmi.android.tv.api.loader.SpiderRetryContract'],
                                  capture_output=True, text=True, timeout=25)
    result = run(revised)
    require(result.returncode == 0 and 'PASS_SPIDER_ACTUAL_PROJECTED_RETRY_AND_LATE_FACTORY' in result.stdout,
            'Spider positive ' + result.stdout + result.stderr)
    print(result.stdout.strip(), flush=True)
    anchor = 'if (!recovery) return null; // retain ordinary upstream clear/destroy behavior'
    require(revised.count(anchor) == 1, 'Spider negative control anchor')
    result = run(revised.replace(anchor, 'if (closed) return null;'))
    require(result.returncode != 0 and 'AssertionError: closed loader falsely succeeded' in result.stderr,
            'Spider negative control ' + result.stdout + result.stderr)
    print('PASS_SPIDER_ACTUAL_PROJECTED_FALSE_SUCCESS_NEGATIVE 1 JVM_DOUBLES_NO_ANDROID', flush=True)


def network_lifecycle_contract(src):
    # Compile and exercise the actual projected lifecycle with deterministic
    # Android boundary doubles. No device, network or DLNA service is claimed.
    rel = 'tv-recovery/src/main/java/com/fingmi/tvrecovery/TvNetworkLifecycle.java'
    lifecycle = apply_edits((src / rel).read_text(encoding='utf-8'), ROWS[rel], rel)
    fixtures = {
        'androidx/annotation/NonNull.java': 'package androidx.annotation; public @interface NonNull {}',
        'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
        'android/os/Bundle.java': 'package android.os; public class Bundle {}',
        'android/os/Looper.java': 'package android.os; public class Looper { public static Looper getMainLooper(){return new Looper();} }',
        'android/os/PowerManager.java': 'package android.os; public class PowerManager { public boolean interactive=true; public boolean isInteractive(){return interactive;} }',
        'android/os/Handler.java': r'''
package android.os;
import java.util.*;
public class Handler {
    private static final List<Runnable> queued=new ArrayList<>();
    public Handler(Looper l){}
    public boolean post(Runnable action){action.run();return true;}
    public boolean postDelayed(Runnable action,long delay){
        if(delay!=300L)throw new AssertionError("unexpected coalescing window");
        queued.add(action);return true;
    }
    public static int pending(){return queued.size();}
    public static void flush(){List<Runnable> work=new ArrayList<>(queued);queued.clear();work.forEach(Runnable::run);}
}''',
        'android/content/Context.java': r'''
package android.content;
public class Context {
    public static final String POWER_SERVICE="power",CONNECTIVITY_SERVICE="connectivity";
    public final android.os.PowerManager power=new android.os.PowerManager();
    public final android.net.ConnectivityManager connectivity=new android.net.ConnectivityManager();
    public Object getSystemService(String name){
        if(POWER_SERVICE.equals(name))return power;
        if(CONNECTIVITY_SERVICE.equals(name))return connectivity;
        return null;
    }
}''',
        'android/content/Intent.java': r'''
package android.content;
public class Intent {
    public static final String ACTION_SCREEN_ON="screen-on",ACTION_SCREEN_OFF="screen-off";
    private final String action;
    public Intent(String action){this.action=action;}
    public String getAction(){return action;}
}''',
        'android/content/IntentFilter.java': 'package android.content; public class IntentFilter { public void addAction(String action){} }',
        'android/content/BroadcastReceiver.java': 'package android.content; public abstract class BroadcastReceiver { public abstract void onReceive(Context context,Intent intent); }',
        'android/app/Activity.java': 'package android.app; public class Activity { public boolean isChangingConfigurations(){return false;} }',
        'android/app/Application.java': r'''
package android.app;
import android.content.*;
import android.os.Bundle;
public class Application extends Context {
    public ActivityLifecycleCallbacks callbacks;
    public BroadcastReceiver receiver;
    public void registerActivityLifecycleCallbacks(ActivityLifecycleCallbacks c){callbacks=c;}
    public Intent registerReceiver(BroadcastReceiver r,IntentFilter filter){receiver=r;return null;}
    public interface ActivityLifecycleCallbacks {
        void onActivityCreated(Activity a,Bundle b);
        void onActivityStarted(Activity a);
        void onActivityResumed(Activity a);
        void onActivityPaused(Activity a);
        void onActivityStopped(Activity a);
        void onActivitySaveInstanceState(Activity a,Bundle b);
        void onActivityDestroyed(Activity a);
    }
}''',
        'android/net/Network.java': 'package android.net; public record Network(int id) {}',
        'android/net/LinkAddress.java': 'package android.net; public record LinkAddress(java.net.InetAddress address) { public java.net.InetAddress getAddress(){return address;} }',
        'android/net/IpPrefix.java': 'package android.net; public record IpPrefix(java.net.InetAddress address) { public java.net.InetAddress getAddress(){return address;} }',
        'android/net/RouteInfo.java': r'''
package android.net;
import java.net.InetAddress;
public record RouteInfo(IpPrefix destination,InetAddress gateway,String iface,boolean defaultRoute) {
    public IpPrefix getDestination(){return destination;}
    public InetAddress getGateway(){return gateway;}
    public String getInterface(){return iface;}
    public boolean isDefaultRoute(){return defaultRoute;}
}''',
        'android/net/LinkProperties.java': r'''
package android.net;
import java.net.InetAddress;
import java.util.*;
public class LinkProperties {
    public final List<InetAddress> dns=new ArrayList<>();
    public final List<LinkAddress> addresses=new ArrayList<>();
    public final List<RouteInfo> routes=new ArrayList<>();
    public int mtu;
    public List<InetAddress> getDnsServers(){return dns;}
    public List<LinkAddress> getLinkAddresses(){return addresses;}
    public List<RouteInfo> getRoutes(){return routes;}
}''',
        'android/net/ConnectivityManager.java': r'''
package android.net;
public class ConnectivityManager {
    public Network current;
    public LinkProperties properties;
    public NetworkCallback callback;
    public Network getActiveNetwork(){return current;}
    public LinkProperties getLinkProperties(Network network){return network.equals(current)?properties:null;}
    public void registerDefaultNetworkCallback(NetworkCallback c){callback=c;}
    public static class NetworkCallback {
        public void onAvailable(Network n){}
        public void onLost(Network n){}
        public void onLinkPropertiesChanged(Network n,LinkProperties p){}
    }
}''',
        'com/fingmi/tvrecovery/NetworkLifecycleContract.java': r'''
package com.fingmi.tvrecovery;
import android.app.*;
import android.content.*;
import android.net.*;
import android.os.Handler;
import java.net.*;
import java.util.*;
public final class NetworkLifecycleContract {
    static int assertions;
    static void check(boolean ok,String why){assertions++;if(!ok)throw new AssertionError(why);}
    static InetAddress ip(String address)throws Exception{return InetAddress.getByName(address);}
    static RouteInfo route(String prefix,String gateway,boolean def)throws Exception{
        return new RouteInfo(new IpPrefix(ip(prefix)),ip(gateway),"fixture0",def);
    }
    static final class Renderer implements TvNetworkLifecycle.Renderer {
        int starts,stops;
        public void start(){starts++;}
        public void stop(){stops++;}
    }
    static void screen(Application app,boolean on){
        app.power.interactive=on;
        app.receiver.onReceive(app,new Intent(on?Intent.ACTION_SCREEN_ON:Intent.ACTION_SCREEN_OFF));
    }
    static void signal(Application app){
        app.connectivity.callback.onLinkPropertiesChanged(app.connectivity.current,app.connectivity.properties);
    }
    static void changed(long before,String why){
        check(Handler.pending()==1,why+" not coalesced");Handler.flush();
        check(TvNetworkLifecycle.generation()==before+1,why+" not observed");
    }
    static void unchanged(long before,String why){
        Handler.flush();check(TvNetworkLifecycle.generation()==before,why+" spuriously advanced generation");
    }
    public static void main(String[] args)throws Exception{
        Application app=new Application(); Network wifi=new Network(1),old=new Network(2);
        LinkProperties lp=new LinkProperties();
        lp.dns.add(ip("192.0.2.53"));lp.dns.add(ip("192.0.2.54"));
        lp.addresses.add(new LinkAddress(ip("192.0.2.10")));
        lp.routes.add(route("0.0.0.0","192.0.2.1",true));
        app.connectivity.current=wifi;app.connectivity.properties=lp;
        Renderer renderer=new Renderer();
        TvNetworkLifecycle lifecycle=TvNetworkLifecycle.get(app,renderer);
        Activity a=new Activity();
        app.callbacks.onActivityStarted(a);app.callbacks.onActivityResumed(a);
        check(renderer.starts==1,"resumed interactive renderer not started");
        screen(app,false);check(renderer.stops==1,"screen off did not stop renderer");
        long before=TvNetworkLifecycle.generation();
        screen(app,true);screen(app,true);lifecycle.startRendererIfNeeded();
        check(renderer.starts==2&&TvNetworkLifecycle.generation()==before+1,
              "screen ON with same resumed Activity did not restart exactly once");
        app.callbacks.onActivityPaused(a);screen(app,false);screen(app,true);
        check(renderer.starts==2,"screen ON started renderer without resumed Activity");
        app.callbacks.onActivityResumed(a);check(renderer.starts==3,"resume did not restart renderer");
        screen(app,false);app.callbacks.onActivityResumed(a);
        check(renderer.starts==3,"noninteractive resume started renderer");
        screen(app,true);check(renderer.starts==4,"interactive screen wake lost renderer");

        before=TvNetworkLifecycle.generation();
        lp.dns.set(0,ip("192.0.2.55"));
        signal(app);signal(app);app.connectivity.callback.onAvailable(wifi);
        changed(before,"same-network DNS change");
        before=TvNetworkLifecycle.generation();Collections.reverse(lp.dns);signal(app);
        changed(before,"DNS priority change");
        before=TvNetworkLifecycle.generation();lp.mtu=1300;
        lp.addresses.set(0,new LinkAddress(ip("192.0.2.11")));
        lp.addresses.add(new LinkAddress(ip("fe80::1")));
        lp.routes.add(route("192.0.2.0","192.0.2.2",false));signal(app);
        unchanged(before,"MTU/non-default route/same family/link-local changes");
        lp.addresses.add(new LinkAddress(ip("2001:db8::10")));signal(app);
        changed(before,"usable IPv6 addition");
        before=TvNetworkLifecycle.generation();lp.routes.set(0,route("0.0.0.0","192.0.2.2",true));
        signal(app);changed(before,"default gateway change");
        before=TvNetworkLifecycle.generation();
        app.connectivity.callback.onLost(old);app.connectivity.callback.onLinkPropertiesChanged(old,new LinkProperties());
        unchanged(before,"stale non-default callback");
        app.connectivity.current=null;app.connectivity.callback.onLost(wifi);
        app.connectivity.current=wifi;app.connectivity.callback.onAvailable(wifi);
        unchanged(before,"short default-network flap");
        screen(app,false);lp.dns.set(0,ip("192.0.2.56"));signal(app);
        screen(app,true);
        check(TvNetworkLifecycle.generation()==before+1,"background change lost wake");
        unchanged(before+1,"queued background link sample double counted wake");
        app.callbacks.onActivityPaused(a);app.callbacks.onActivityStopped(a);
        screen(app,false);screen(app,true);
        check(renderer.starts==5,"no-started-Activity wake resurrected renderer");
        System.out.println("PASS_TV_PROJECTED_NETWORK_LINK_AND_RENDERER "+assertions+" ANDROID_DOUBLES_NO_DEVICE");
    }
}'''
    }
    fixtures['com/fingmi/tvrecovery/TvNetworkLifecycle.java'] = lifecycle
    fixtures['com/fingmi/tvrecovery/DefaultNetworkChange.java'] = (
        src / 'tv-recovery/src/main/java/com/fingmi/tvrecovery/DefaultNetworkChange.java').read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='network-lifecycle-contract-') as tmp:
        root = Path(tmp)
        paths = []
        for name, body in fixtures.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding='utf-8')
            paths.append(str(target))
        java = Path(os.environ['JAVA_HOME']) / 'bin'
        subprocess.run([str(java / 'javac'), '--release', '17', '-d', str(root), *paths],
                       check=True, timeout=40)
        subprocess.run([str(java / 'java'), '-ea', '-cp', str(root),
                        'com.fingmi.tvrecovery.NetworkLifecycleContract'], check=True, timeout=20)
