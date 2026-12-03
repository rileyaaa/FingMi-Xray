#!/usr/bin/env python3
"""Exact staged-to-final host foreground repair; no changes to historical port pins."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROWS = json.loads("{\n  \"app/src/main/java/com/fingmi/integration/recovery/FongMiNetworkRecovery.java\": {\n    \"base\": \"6b4495c6fdc7fab013cc2f38ab37a7937dfc6a72\",\n    \"edits\": [\n      [\n        \"        lifecycle = TvNetworkLifecycle.get(application, new TvNetworkLifecycle.Renderer() {\\n            @Override public void start() { TvDlnaLifecycle.start(application); }\\n            @Override public void stop() { TvDlnaLifecycle.stop(application); }\\n        });\",\n        \"        lifecycle = install(application);\"\n      ],\n      [\n        \"    private static boolean hasInternetCapability(Context context) {\",\n        \"    /** Install before the first Activity, including direct playback entry. */\\n    public static TvNetworkLifecycle install(Application application) {\\n        return TvNetworkLifecycle.get(application, new TvNetworkLifecycle.Renderer() {\\n            @Override public void start() { TvDlnaLifecycle.start(application); }\\n            @Override public void stop() { TvDlnaLifecycle.stop(application); }\\n        });\\n    }\\n\\n    private static boolean hasInternetCapability(Context context) {\"\n      ],\n      [\n        \"    private final TvNetworkLifecycle lifecycle;\",\n        \"    private final TvNetworkLifecycle lifecycle;\\n    private final Runnable generationListener = this::check;\"\n      ],\n      [\n        \"                    @Override public void clearSpiders(Runnable after) { BaseLoader.get().clear(after); }\",\n        \"                    @Override public void clearSpiders(Runnable after) { BaseLoader.get().clear(after); }\\n                    @Override public void clearSpiders(Runnable after, Runnable failed, boolean retry) {\\n                        BaseLoader.get().clearForNetworkRecovery(after, failed, retry);\\n                    }\"\n      ],\n      [\n        \"                });\\n    }\\n\",\n        \"                });\\n        TvNetworkLifecycle.addGenerationListener(generationListener);\\n    }\\n\"\n      ],\n      [\n        \"    @Override public void close() { coordinator.close(); }\",\n        \"    @Override public void close() {\\n        TvNetworkLifecycle.removeGenerationListener(generationListener);\\n        coordinator.close();\\n    }\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/App.java\": {\n    \"base\": \"9ea49858b4f7193a94f0fbac3058f1a6c5ef49da\",\n    \"edits\": [\n      [\n        \"        Notify.createChannel();\\n        registerActivityLifecycleCallbacks(this);\",\n        \"        Notify.createChannel();\\n        if (isMainProcess()) com.fingmi.integration.recovery.FongMiNetworkRecovery.install(this);\\n        registerActivityLifecycleCallbacks(this);\"\n      ]\n    ]\n  },\n  \"app/src/mobile/java/com/fongmi/android/tv/ui/fragment/VodFragment.java\": {\n    \"base\": \"d72a9126c405fb246afe60dc8034b1dba6bd4f31\",\n    \"edits\": [\n      [\n        \"    private void homeContent() {\",\n        \"    public void cancelNetworkRecoveryRequests() {\\n        if (mViewModel != null) mViewModel.cancelResultRequest();\\n    }\\n\\n    public void recoverNetworkContent() {\\n        if (mViewModel != null && isAdded() && getView() != null) homeContent();\\n    }\\n\\n    private void homeContent() {\"\n      ]\n    ]\n  },\n  \"app/src/mobile/java/com/fongmi/android/tv/ui/activity/HomeActivity.java\": {\n    \"base\": \"10c378cbfd52a0f111cf4530b8c0003901a79d50\",\n    \"edits\": [\n      [\n        \"import com.fongmi.android.tv.App;\",\n        \"import com.fingmi.integration.recovery.FongMiNetworkRecovery;\\nimport com.fongmi.android.tv.App;\"\n      ],\n      [\n        \"    private boolean actionReady;\",\n        \"    private boolean actionReady;\\n    private boolean recoveryResumed;\\n    private FongMiNetworkRecovery mNetworkRecovery;\"\n      ],\n      [\n        \"        initFragment(savedInstanceState);\\n        Updater.get().start(this, false);\",\n        \"        initFragment(savedInstanceState);\\n        mNetworkRecovery = new FongMiNetworkRecovery(getApplication(),\\n                () -> {\\n                    new ViewModelProvider(this).get(SiteViewModel.class).cancelResultRequest();\\n                    for (Fragment fragment : getSupportFragmentManager().getFragments()) {\\n                        if (fragment instanceof VodFragment vod) vod.cancelNetworkRecoveryRequests();\\n                    }\\n                },\\n                () -> { },\\n                () -> actionReady && recoveryResumed && !isFinishing() && !isDestroyed(),\\n                () -> {\\n                    for (Fragment fragment : getSupportFragmentManager().getFragments()) {\\n                        if (fragment instanceof VodFragment vod) vod.recoverNetworkContent();\\n                    }\\n                });\\n        Updater.get().start(this, false);\"\n      ],\n      [\n        \"    private void onConfigReady() {\\n        actionReady = true;\\n        consumeAction();\\n    }\",\n        \"    private void onConfigReady() {\\n        if (isFinishing() || isDestroyed()) return;\\n        actionReady = true;\\n        consumeAction();\\n        checkNetworkRecovery();\\n    }\\n\\n    private void checkNetworkRecovery() {\\n        if (actionReady && recoveryResumed && !isFinishing() && !isDestroyed()\\n                && mNetworkRecovery != null) mNetworkRecovery.check();\\n    }\\n\\n    @Override\\n    protected void onResume() {\\n        super.onResume();\\n        recoveryResumed = true;\\n        checkNetworkRecovery();\\n    }\\n\\n    @Override\\n    public void onWindowFocusChanged(boolean hasFocus) {\\n        super.onWindowFocusChanged(hasFocus);\\n        if (hasFocus) checkNetworkRecovery();\\n    }\\n\\n    @Override\\n    protected void onPause() {\\n        recoveryResumed = false;\\n        super.onPause();\\n    }\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n        if (--instanceCount\",\n        \"    protected void onDestroy() {\\n        recoveryResumed = false;\\n        if (mNetworkRecovery != null) {\\n            mNetworkRecovery.close();\\n            mNetworkRecovery = null;\\n        }\\n        if (--instanceCount\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java\": {\n    \"base\": \"c7a3a03290da7f28bf65cdb6ef7aae9bcbabe850\",\n    \"edits\": [\n      [\n        \"    private PlaybackResume pendingResume;\",\n        \"    private PlaybackResume pendingResume;\\n    private boolean playbackRecoveryResumed;\\n    private final Runnable playbackNetworkListener = this::checkPlaybackNetworkGeneration;\\n    private long playbackNetworkGeneration = com.fingmi.tvrecovery.TvNetworkLifecycle.generation();\"\n      ],\n      [\n        \"    private void activateService() {\",\n        \"    /** Wake directly into either host's existing playback; do not replace its transport. */\\n    private void checkPlaybackNetworkGeneration() {\\n        if (!playbackRecoveryResumed || isFinishing() || isDestroyed()\\n                || !isNativePlaybackCurrent() || !player().hasPlaySpec()) return;\\n        long generation = com.fingmi.tvrecovery.TvNetworkLifecycle.generation();\\n        if (playbackNetworkGeneration == generation) return;\\n        playbackNetworkGeneration = generation;\\n        // Only retire idle sockets; never cancel active playback or change proxy/trust.\\n        OkHttp.dns().resetForNetworkChange();\\n        player().getPlaybackHttpClient(OkHttp.player()).connectionPool().evictAll();\\n    }\\n\\n    protected void onPlaybackBindingReady() {}\\n\\n    private void activateService() {\"\n      ],\n      [\n        \"        if (isWebPlaybackActive() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED)) restoreWebPlayback();\\n        syncPlaybackState();\",\n        \"        if (isWebPlaybackActive() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED)) restoreWebPlayback();\\n        checkPlaybackNetworkGeneration();\\n        onPlaybackBindingReady();\\n        syncPlaybackState();\"\n      ],\n      [\n        \"    protected void onResume() {\\n        super.onResume();\\n        claimBinding();\",\n        \"    protected void onResume() {\\n        super.onResume();\\n        playbackRecoveryResumed = true;\\n        com.fingmi.tvrecovery.TvNetworkLifecycle.addGenerationListener(playbackNetworkListener);\\n        claimBinding();\"\n      ],\n      [\n        \"        if (!isWebPlaybackActive()) {\\n            resumePlayback();\",\n        \"        if (!isWebPlaybackActive()) {\\n            checkPlaybackNetworkGeneration();\\n            resumePlayback();\"\n      ],\n      [\n        \"    protected void onPause() {\\n        if (webView != null\",\n        \"    public void onWindowFocusChanged(boolean hasFocus) {\\n        super.onWindowFocusChanged(hasFocus);\\n        if (hasFocus) checkPlaybackNetworkGeneration();\\n    }\\n\\n    @Override\\n    protected void onPause() {\\n        playbackRecoveryResumed = false;\\n        com.fingmi.tvrecovery.TvNetworkLifecycle.removeGenerationListener(playbackNetworkListener);\\n        if (webView != null\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n\",\n        \"    protected void onDestroy() {\\n        playbackRecoveryResumed = false;\\n        com.fingmi.tvrecovery.TvNetworkLifecycle.removeGenerationListener(playbackNetworkListener);\\n\"\n      ]\n    ]\n  },\n  \"app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java\": {\n    \"base\": \"66b48af56219dbf8d1ace9eed7e765afe29f15ba\",\n    \"edits\": [\n      [\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                if (resources != null && !isNativePlaybackCurrent()) {\\n                    mXray.stop(false);\\n                    return;\\n                }\\n                if (!isBindingOwner()) return;\\n                if (resources != null) {\\n                    if (mViewModel != null) mViewModel.cancelXrayTransitionRequests();\\n                    Source.get().stop();\\n                    OkHttp.cancelAll();\\n                    if (mVod != null) mVod.clearPreloadForXray();\\n                    clearArtworkTarget();\\n                }\\n                if (isBindingOwner()) {\\n                    clearPlaybackDanmakuSource();\\n                    player().setPlaybackProxy(resources, preserve);\\n                    updatePlaybackDanmakuClient();\\n                }\\n            }\\n\",\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                queueDeferredXrayProxy(resources, preserve, false);\\n            }\\n\"\n      ],\n      [\n        \"            @Override public void onProxyError() {\\n                if (!isBindingOwner()) return;\\n                mXrayProxyFailed = player().hasXraySession();\\n                if (!mXrayProxyFailed) return;\\n                clearPlaybackDanmakuSource();\\n                player().clearPlaybackProxyPreservingState();\\n                updatePlaybackDanmakuClient();\\n            }\",\n        \"            @Override public void onProxyError() {\\n                queueDeferredXrayProxy(null, false, true);\\n            }\"\n      ],\n      [\n        \"    private XrayPlaybackSession mXray;\",\n        \"    private XrayPlaybackSession mXray;\\n    private boolean mXrayOutputSuspended;\\n    private XrayHttpClient deferredXrayProxy;\\n    private boolean deferredXrayPreserve;\\n    private boolean deferredXrayPending;\\n    private boolean deferredXrayError;\\n    private boolean deferredXrayApplying;\\n    private long deferredXraySerial;\"\n      ],\n      [\n        \"        boolean preservePlayback = !isFinishing()\\n                && !PlayerSetting.isBackgroundOff()\\n                && isNativePlaybackCurrent()\\n                && player().hasPlaySpec();\\n        if (mXray != null) mXray.stop(preservePlayback);\",\n        \"        mXrayOutputSuspended = !isFinishing() && PlayerSetting.isBackgroundOff()\\n                && !isInPictureInPictureMode();\\n        if (isFinishing() && mXray != null) {\\n            retireDeferredXrayProxy();\\n            mXray.stop(false);\\n        }\\n        // Common PlaybackActivity pauses only the owned output; keep Core and snapshot.\"\n      ],\n      [\n        \"    @Override\\n    protected void onStart() {\",\n        \"    private void applyXrayProxyChanged(XrayHttpClient resources, boolean preserve, long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        if (resources != null && !isNativePlaybackCurrent()) {\\n            mXray.stop(false);\\n            return;\\n        }\\n        if (resources != null) {\\n            if (mViewModel != null) mViewModel.cancelXrayTransitionRequests();\\n            Source.get().stop();\\n            OkHttp.cancelAll();\\n            if (mVod != null) mVod.clearPreloadForXray();\\n            clearArtworkTarget();\\n        }\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().setPlaybackProxy(resources, preserve);\\n        if (finishDeferredXrayProxy(serial)) updatePlaybackDanmakuClient();\\n    }\\n\\n    private void applyDeferredXrayProxyError(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        mXrayProxyFailed = player().hasXraySession();\\n        if (!mXrayProxyFailed) {\\n            finishDeferredXrayProxy(serial);\\n            return;\\n        }\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().clearPlaybackProxyPreservingState();\\n        if (finishDeferredXrayProxy(serial)) updatePlaybackDanmakuClient();\\n    }\\n\\n    @Override\\n    protected void onPlaybackBindingReady() {\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    private void queueDeferredXrayProxy(XrayHttpClient resources, boolean preserve, boolean error) {\\n        deferredXrayProxy = resources;\\n        deferredXrayPreserve = preserve;\\n        deferredXrayError = error;\\n        deferredXrayPending = true;\\n        ++deferredXraySerial;\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    private boolean isDeferredXrayCurrent(long serial) {\\n        return deferredXrayPending && deferredXraySerial == serial && !isDestroyed()\\n                && service() != null && isBindingOwner()\\n                && (deferredXrayProxy == null || (!isFinishing() && !mXrayOutputSuspended\\n                    && mXray != null && mXray.resources() == deferredXrayProxy));\\n    }\\n\\n    private boolean finishDeferredXrayProxy(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return false;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n        return true;\\n    }\\n\\n    private void retireDeferredXrayProxy() {\\n        ++deferredXraySerial;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n    }\\n\\n    private void restoreDeferredXrayProxy() {\\n        if (deferredXrayApplying) return;\\n        deferredXrayApplying = true;\\n        try {\\n            while (deferredXrayPending) {\\n                long serial = deferredXraySerial;\\n                if (!isDeferredXrayCurrent(serial)) return;\\n                if (deferredXrayError) applyDeferredXrayProxyError(serial);\\n                else applyXrayProxyChanged(deferredXrayProxy, deferredXrayPreserve, serial);\\n                // A synchronous callback can replace the event while delivery is\\n                // active. Never clear that newer event or resume over it.\\n                if (!deferredXrayPending || deferredXraySerial == serial) return;\\n            }\\n        } finally {\\n            deferredXrayApplying = false;\\n        }\\n    }\\n\\n    @Override\\n    protected void onResume() {\\n        super.onResume();\\n        mXrayOutputSuspended = false;\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    @Override\\n    protected void onStart() {\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n        mInput.cancelSeek();\",\n        \"    protected void onDestroy() {\\n        retireDeferredXrayProxy();\\n        mXrayOutputSuspended = true;\\n        mInput.cancelSeek();\"\n      ],\n      [\n        \"        mVod.onPlaybackServiceReady();\",\n        \"        restoreDeferredXrayProxy();\\n        mVod.onPlaybackServiceReady();\"\n      ]\n    ]\n  },\n  \"app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java\": {\n    \"base\": \"6ac3d00e5e5bc34a5304757e19dc6b75baec6d5c\",\n    \"edits\": [\n      [\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                if (!isBindingOwner()) {\\n                    if (resources != null) mXray.stop(false);\\n                    return;\\n                }\\n                boolean refreshMetadata = resources != null || mXrayRefreshMetadataOnDetach;\\n                mXrayRefreshMetadataOnDetach = false;\\n                cancelXrayMetadataRequests();\\n                // Pending channel resolution clears the old playback key.\\n                // The actual binding owner still owns the pending proxy.\\n                if (service() != null && isBindingOwner()) {\\n                    clearPlaybackDanmakuSource();\\n                    player().setPlaybackProxy(resources, preserve);\\n                    updatePlaybackDanmakuClient();\\n                }\\n                if (isFinishing() || isDestroyed()) return;\\n                if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(resources != null || isAutoXrayWaiting());\\n                setWidgetLogoSuppressed(resources != null || isAutoXrayWaiting());\\n                if (mChannel != null) {\\n                    setArtwork();\\n                    if (refreshMetadata) refreshXrayAwareMetadata();\\n                }\\n            }\\n\",\n        \"            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {\\n                queueDeferredXrayProxy(resources, preserve, false);\\n            }\\n\"\n      ],\n      [\n        \"            @Override public void onProxyError() {\\n                if (!isBindingOwner()) return;\\n                mXrayRefreshMetadataOnDetach = false;\\n                cancelXrayMetadataRequests();\\n                if (service() != null && isBindingOwner()) {\\n                    clearPlaybackDanmakuSource();\\n                    player().clearPlaybackProxyPreservingState();\\n                    updatePlaybackDanmakuClient();\\n                }\\n                if (isFinishing() || isDestroyed()) return;\\n                if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(isAutoXrayWaiting());\\n                setWidgetLogoSuppressed(isAutoXrayWaiting());\\n                if (mChannel != null) {\\n                    setArtwork();\\n                    refreshXrayAwareMetadata();\\n                }\\n            }\",\n        \"            @Override public void onProxyError() {\\n                queueDeferredXrayProxy(null, false, true);\\n            }\"\n      ],\n      [\n        \"    private XrayPlaybackSession mXray;\",\n        \"    private XrayPlaybackSession mXray;\\n    private boolean mXrayOutputSuspended;\\n    private XrayHttpClient deferredXrayProxy;\\n    private boolean deferredXrayPreserve;\\n    private boolean deferredXrayPending;\\n    private boolean deferredXrayError;\\n    private boolean deferredXrayApplying;\\n    private long deferredXraySerial;\"\n      ],\n      [\n        \"        mLive.onPlaybackServiceReady();\\n        if (isBindingOwner()) mLiveAuto.resume(mXray);\",\n        \"        restoreDeferredXrayProxy();\\n        mLive.onPlaybackServiceReady();\\n        resumeDeferredLivePlayback();\"\n      ],\n      [\n        \"                    if (mXrayPendingChannelResume) {\",\n        \"                    if (mXrayPendingChannelResume && !mXrayOutputSuspended && !deferredXrayPending) {\"\n      ],\n      [\n        \"        super.onStart();\\n        if (isBindingOwner()) mLiveAuto.resume(mXray);\\n        mClock.stop().start();\",\n        \"        super.onStart();\\n        mClock.stop().start();\"\n      ],\n      [\n        \"        if (isBindingOwner()) mLiveAuto.resume(mXray);\\n    }\\n\\n    @Override\\n    protected void onStop() {\",\n        \"        mXrayOutputSuspended = false;\\n        restoreDeferredXrayProxy();\\n        resumeDeferredLivePlayback();\\n    }\\n\\n    private void resumeDeferredLivePlayback() {\\n        if (mXrayOutputSuspended || deferredXrayPending || service() == null\\n                || !isBindingOwner() || mXray == null || isFinishing() || isDestroyed()) return;\\n        if (mXrayPendingChannelResume && mXray.state() == XraySessionListener.RUNNING) {\\n            mXrayPendingChannelResume = false;\\n            mLive.resumeChannelAfterXrayStart();\\n        }\\n        mLiveAuto.resume(mXray);\\n    }\\n\\n    @Override\\n    protected void onStop() {\"\n      ],\n      [\n        \"        boolean preservePlayback = !isFinishing()\\n                && !PlayerSetting.isBackgroundOff()\\n                && hasNativePlaybackSession();\\n        mLiveAuto.suspend(!isFinishing() && isBindingOwner() && !hasNativePlaybackSession());\\n        mXrayPendingChannelResume = false;\\n        mXrayStartedFromExistingPlayback = false;\\n        mXrayRefreshMetadataOnDetach = false;\\n        if (mXray != null) mXray.stop(preservePlayback);\",\n        \"        mXrayOutputSuspended = !isFinishing() && PlayerSetting.isBackgroundOff()\\n                && !isInPictureInPictureMode();\\n        if (isFinishing()) {\\n            mLiveAuto.suspend(false);\\n            retireDeferredXrayProxy();\\n            mXrayPendingChannelResume = false;\\n            mXrayStartedFromExistingPlayback = false;\\n            mXrayRefreshMetadataOnDetach = false;\\n            if (mXray != null) mXray.stop(false);\\n        } else if (mXrayOutputSuspended) {\\n            mLiveAuto.suspend(true);\\n        }\\n        // Common PlaybackActivity pauses only the owned output; keep Core and snapshot.\"\n      ],\n      [\n        \"    @Override\\n    protected void onStart() {\",\n        \"    private void applyXrayProxyChanged(XrayHttpClient resources, boolean preserve, long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        boolean refreshMetadata = resources != null || mXrayRefreshMetadataOnDetach;\\n        cancelXrayMetadataRequests();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().setPlaybackProxy(resources, preserve);\\n        if (!finishDeferredXrayProxy(serial)) return;\\n        mXrayRefreshMetadataOnDetach = false;\\n        updatePlaybackDanmakuClient();\\n        if (isFinishing() || isDestroyed() || deferredXrayPending || deferredXraySerial != serial) return;\\n        if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(resources != null || isAutoXrayWaiting());\\n        setWidgetLogoSuppressed(resources != null || isAutoXrayWaiting());\\n        if (mChannel != null) {\\n            setArtwork();\\n            if (refreshMetadata) refreshXrayAwareMetadata();\\n        }\\n    }\\n\\n    private void applyDeferredXrayProxyError(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        cancelXrayMetadataRequests();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        clearPlaybackDanmakuSource();\\n        if (!isDeferredXrayCurrent(serial)) return;\\n        player().clearPlaybackProxyPreservingState();\\n        if (!finishDeferredXrayProxy(serial)) return;\\n        mXrayRefreshMetadataOnDetach = false;\\n        updatePlaybackDanmakuClient();\\n        if (isFinishing() || isDestroyed() || deferredXrayPending || deferredXraySerial != serial) return;\\n        if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(isAutoXrayWaiting());\\n        setWidgetLogoSuppressed(isAutoXrayWaiting());\\n        if (mChannel != null) {\\n            setArtwork();\\n            refreshXrayAwareMetadata();\\n        }\\n    }\\n\\n    @Override\\n    protected void onPlaybackBindingReady() {\\n        boolean hadPending = deferredXrayPending;\\n        restoreDeferredXrayProxy();\\n        if (hadPending && !deferredXrayPending) resumeDeferredLivePlayback();\\n    }\\n\\n    private void queueDeferredXrayProxy(XrayHttpClient resources, boolean preserve, boolean error) {\\n        deferredXrayProxy = resources;\\n        deferredXrayPreserve = preserve;\\n        deferredXrayError = error;\\n        deferredXrayPending = true;\\n        ++deferredXraySerial;\\n        restoreDeferredXrayProxy();\\n    }\\n\\n    private boolean isDeferredXrayCurrent(long serial) {\\n        return deferredXrayPending && deferredXraySerial == serial && !isDestroyed()\\n                && service() != null && isBindingOwner()\\n                && (deferredXrayProxy == null || (!isFinishing() && !mXrayOutputSuspended\\n                    && mXray != null && mXray.resources() == deferredXrayProxy));\\n    }\\n\\n    private boolean finishDeferredXrayProxy(long serial) {\\n        if (!isDeferredXrayCurrent(serial)) return false;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n        return true;\\n    }\\n\\n    private void retireDeferredXrayProxy() {\\n        ++deferredXraySerial;\\n        deferredXrayPending = false;\\n        deferredXrayProxy = null;\\n        deferredXrayError = false;\\n    }\\n\\n    private void restoreDeferredXrayProxy() {\\n        if (deferredXrayApplying) return;\\n        deferredXrayApplying = true;\\n        try {\\n            while (deferredXrayPending) {\\n                long serial = deferredXraySerial;\\n                if (!isDeferredXrayCurrent(serial)) return;\\n                if (deferredXrayError) applyDeferredXrayProxyError(serial);\\n                else applyXrayProxyChanged(deferredXrayProxy, deferredXrayPreserve, serial);\\n                // A synchronous callback can replace the event while delivery is\\n                // active. Never clear that newer event or resume over it.\\n                if (!deferredXrayPending || deferredXraySerial == serial) return;\\n            }\\n        } finally {\\n            deferredXrayApplying = false;\\n        }\\n    }\\n\\n    @Override\\n    protected void onStart() {\"\n      ],\n      [\n        \"    protected void onDestroy() {\\n        mInput.cancelSeek();\",\n        \"    protected void onDestroy() {\\n        retireDeferredXrayProxy();\\n        mXrayOutputSuspended = true;\\n        mInput.cancelSeek();\"\n      ],\n      [\n        \"                    mLiveAuto.proxyReady();\",\n        \"                    if (!mXrayOutputSuspended && !deferredXrayPending) mLiveAuto.proxyReady();\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/api/loader/BaseLoader.java\": {\n    \"base\": \"9c2f598f91431cccf7de200c05f8473b8fc7e58f\",\n    \"edits\": [\n      [\n        \"    private final Executor clearExecutor = MoreExecutors.newSequentialExecutor(Task.executor());\",\n        \"    private final Executor clearExecutor = MoreExecutors.newSequentialExecutor(Task.executor());\\n    // Owned exclusively by the sequential clear executor.\\n    private final List<SpiderLoader> pendingRecoveryClears = new ArrayList<>();\"\n      ],\n      [\n        \"        clear(false, onComplete);\",\n        \"        clear(false, onComplete, null);\"\n      ],\n      [\n        \"        clear(true, null);\",\n        \"        clear(true, null, null);\"\n      ],\n      [\n        \"    private void clear(boolean exiting, Runnable onComplete) {\",\n        \"    public void clearForNetworkRecovery(Runnable done, Runnable failed, boolean retry) {\\n        if (retry) {\\n            synchronized (this) {\\n                clearExecutor.execute(() -> finishRecoveryClear(List.of(), done, failed));\\n            }\\n        } else {\\n            clear(false, done, failed);\\n        }\\n    }\\n\\n    private void finishRecoveryClear(List<SpiderLoader> previous, Runnable done, Runnable failed) {\\n        List<SpiderLoader> targets = new ArrayList<>(pendingRecoveryClears);\\n        for (SpiderLoader loader : previous) {\\n            if (!targets.contains(loader)) targets.add(loader);\\n        }\\n        pendingRecoveryClears.clear();\\n        for (SpiderLoader loader : targets) {\\n            try {\\n                loader.clearForNetworkRecovery();\\n            } catch (RuntimeException | Error failure) {\\n                pendingRecoveryClears.add(loader);\\n            }\\n        }\\n        App.post(pendingRecoveryClears.isEmpty() ? done : failed);\\n    }\\n\\n    private void clear(boolean exiting, Runnable onComplete, Runnable onFailure) {\"\n      ],\n      [\n        \"                try {\\n                    clearLoaders(previous, retired);\\n                } finally {\\n                    if (onComplete != null) App.post(onComplete);\\n                }\",\n        \"                if (onFailure != null) {\\n                    finishRecoveryClear(previous, onComplete, onFailure);\\n                    return;\\n                }\\n                try {\\n                    clearLoaders(previous, retired);\\n                    if (onComplete != null) App.post(onComplete);\\n                } finally {\\n                    if (exiting) pendingRecoveryClears.clear();\\n                }\"\n      ]\n    ]\n  },\n  \"tv-recovery/src/main/java/com/fingmi/tvrecovery/TvNetworkLifecycle.java\": {\n    \"base\": \"97a04e5cad533cd5d2b94a4a64c5fdaf500ada1a\",\n    \"edits\": [\n      [\n        \"import android.os.Bundle;\",\n        \"import android.os.Bundle;\\nimport android.os.Handler;\\nimport android.os.Looper;\\nimport android.net.ConnectivityManager;\\nimport android.net.Network;\"\n      ],\n      [\n        \"import java.util.Set;\",\n        \"import java.util.Set;\\nimport java.util.ArrayList;\\nimport java.util.List;\"\n      ],\n      [\n        \" * A generation advances only when the app returns from a real background /\\n * screen-off interval.\",\n        \" * A generation advances on a real background / screen-off return or a\\n * foreground change of the default network.\"\n      ],\n      [\n        \"    private long generation;\",\n        \"    private final DefaultNetworkChange defaultNetworkChange = new DefaultNetworkChange();\\n    private final Set<Runnable> generationListeners = Collections.newSetFromMap(new IdentityHashMap<>());\\n    private long generation;\"\n      ],\n      [\n        \"        application.registerReceiver(screenReceiver, filter);\",\n        \"        application.registerReceiver(screenReceiver, filter);\\n        observeDefaultNetwork(application);\"\n      ],\n      [\n        \"    public static long generation() {\",\n        \"    private void observeDefaultNetwork(Application application) {\\n        ConnectivityManager connectivity = (ConnectivityManager) application.getSystemService(Context.CONNECTIVITY_SERVICE);\\n        if (connectivity == null) return;\\n        Handler main = new Handler(Looper.getMainLooper());\\n        try {\\n            sampleDefaultNetwork(connectivity);\\n            connectivity.registerDefaultNetworkCallback(new ConnectivityManager.NetworkCallback() {\\n                @Override public void onAvailable(@NonNull Network network) {\\n                    main.post(() -> sampleDefaultNetwork(connectivity));\\n                }\\n                @Override public void onLost(@NonNull Network network) {\\n                    main.post(() -> sampleDefaultNetwork(connectivity));\\n                }\\n            });\\n        } catch (SecurityException ignored) {\\n            // The existing foreground/screen recovery remains available.\\n        }\\n    }\\n\\n    private void sampleDefaultNetwork(ConnectivityManager connectivity) {\\n        Network network;\\n        try {\\n            network = connectivity.getActiveNetwork();\\n        } catch (SecurityException ignored) {\\n            return;\\n        }\\n        synchronized (this) {\\n            if (!defaultNetworkChange.observe(network, !startedActivities.isEmpty() && !backgroundPending)) return;\\n            generation++;\\n        }\\n        notifyGenerationListeners();\\n    }\\n\\n    /** Called by main-thread Home and playback lifecycle owners. */\\n    public static void addGenerationListener(Runnable listener) {\\n        TvNetworkLifecycle current = instance;\\n        if (current != null) synchronized (current) { current.generationListeners.add(listener); }\\n    }\\n\\n    public static void removeGenerationListener(Runnable listener) {\\n        TvNetworkLifecycle current = instance;\\n        if (current != null) synchronized (current) { current.generationListeners.remove(listener); }\\n    }\\n\\n    private void notifyGenerationListeners() {\\n        List<Runnable> listeners;\\n        synchronized (this) { listeners = new ArrayList<>(generationListeners); }\\n        for (Runnable listener : listeners) {\\n            synchronized (this) { if (!generationListeners.contains(listener)) continue; }\\n            listener.run();\\n        }\\n    }\\n\\n    public static long generation() {\"\n      ],\n      [\n        \"            backgroundPending = false;\\n            generation++;\\n        }\\n    }\",\n        \"            backgroundPending = false;\\n            generation++;\\n        }\\n        notifyGenerationListeners();\\n    }\"\n      ]\n    ]\n  },\n  \"app/src/main/java/com/fongmi/android/tv/api/loader/SpiderLoader.java\": {\n    \"base\": \"14903668e04c0c2ede7b04185a7d772be121898c\",\n    \"edits\": [\n      [\n        \"import java.util.ArrayList;\",\n        \"import java.util.ArrayList;\\nimport java.util.Collections;\\nimport java.util.IdentityHashMap;\\nimport java.util.Set;\"\n      ],\n      [\n        \"    private boolean destroyed;\",\n        \"    private boolean destroyed;\\n    // Only the serialized recovery clear retries failed targets. Late creation\\n    // records its own retirement result under the loader monitor.\\n    private final Set<Spider> failedCloses = Collections.newSetFromMap(new IdentityHashMap<>());\\n    private boolean referencesPending;\\n    private int creating;\"\n      ],\n      [\n        \"    public final void clear() {\\n        throwFailure(closeLoader());\\n    }\",\n        \"    public final void clear() {\\n        throwFailure(closeLoader(false));\\n    }\\n\\n    final void clearForNetworkRecovery() {\\n        throwFailure(closeLoader(true));\\n    }\"\n      ],\n      [\n        \"        Throwable failure = closeLoader();\",\n        \"        Throwable failure = closeLoader(false);\"\n      ],\n      [\n        \"            active = new ArrayList<>(spiders.values());\\n            spiders.clear();\",\n        \"            Set<Spider> retained = Collections.newSetFromMap(new IdentityHashMap<>());\\n            retained.addAll(spiders.values());\\n            retained.addAll(failedCloses);\\n            active = new ArrayList<>(retained);\\n            spiders.clear();\\n            failedCloses.clear();\"\n      ],\n      [\n        \"    private Throwable closeLoader() {\\n        List<FutureTask<Spider>> pending;\\n        List<Spider> active;\\n        synchronized (this) {\\n            if (closed) return null;\\n            closed = true;\\n            pending = new ArrayList<>(loading.values());\\n            active = new ArrayList<>(spiders.values());\\n            loading.clear();\\n        }\\n        for (FutureTask<Spider> task : pending) task.cancel(true);\\n        Throwable failure = null;\\n        for (Spider spider : active) failure = closeSpider(spider, failure);\\n        return clearReferences(failure);\\n    }\",\n        \"    private Throwable closeLoader(boolean recovery) {\\n        List<FutureTask<Spider>> pending;\\n        List<Spider> active;\\n        synchronized (this) {\\n            if (closed) {\\n                if (!recovery) return null; // retain ordinary upstream clear/destroy behavior\\n                pending = List.of();\\n                active = new ArrayList<>(failedCloses);\\n            } else {\\n                closed = true;\\n                pending = new ArrayList<>(loading.values());\\n                active = new ArrayList<>(spiders.values());\\n                loading.clear();\\n                referencesPending = true;\\n            }\\n            failedCloses.clear();\\n        }\\n        for (FutureTask<Spider> task : pending) task.cancel(true);\\n        Throwable failure = null;\\n        for (Spider spider : active) {\\n            Throwable issue = closeSpider(spider, null);\\n            if (issue != null) {\\n                synchronized (this) { failedCloses.add(spider); }\\n                failure = mergeFailure(failure, issue);\\n            }\\n        }\\n        synchronized (this) {\\n            // A cancelled FutureTask may still be executing factory/init code.\\n            // Do not report success or clear its runtime references while it\\n            // is retiring. BaseLoader retries on its existing serial executor.\\n            if (recovery && (creating != 0 || !failedCloses.isEmpty())) {\\n                return failure != null ? failure : new IllegalStateException(\\\"Crawler retirement incomplete\\\");\\n            }\\n            if (!referencesPending) return failure;\\n        }\\n        Throwable issue = clearReferences(null);\\n        if (issue == null) synchronized (this) { referencesPending = false; }\\n        return mergeFailure(failure, issue);\\n    }\\n\\n    private static Throwable mergeFailure(Throwable first, Throwable next) {\\n        if (first == null) return next;\\n        if (next != null && next != first) first.addSuppressed(next);\\n        return first;\\n    }\"\n      ],\n      [\n        \"    private Spider createSpider(String key, Context context, String ext, Callable<Spider> factory) throws Exception {\\n        Spider spider = factory.call();\\n        if (!closed) spider.init(context, ext);\\n        cacheSpider(key, spider);\\n        return spider;\\n    }\",\n        \"    private Spider createSpider(String key, Context context, String ext, Callable<Spider> factory) throws Exception {\\n        synchronized (this) {\\n            checkOpen();\\n            creating++;\\n        }\\n        try {\\n            Spider spider = factory.call();\\n            try {\\n                if (!closed) spider.init(context, ext);\\n            } catch (Exception | Error failure) {\\n                // If init raced retirement, the allocated spider still needs\\n                // the same close/destroy ownership as a late successful init.\\n                if (closed) {\\n                    try { retireSpider(key, spider); }\\n                    catch (CancellationException retired) { failure.addSuppressed(retired); }\\n                } else {\\n                    Throwable cleanup = destroySpider(spider, closeSpider(spider, null));\\n                    if (cleanup != null && cleanup != failure) failure.addSuppressed(cleanup);\\n                }\\n                throw failure;\\n            }\\n            cacheSpider(key, spider);\\n            return spider;\\n        } finally {\\n            synchronized (this) { creating--; }\\n        }\\n    }\"\n      ],\n      [\n        \"            if (!exiting) spiders.put(key, spider);\",\n        \"            if (!exiting) {\\n                spiders.put(key, spider);\\n                if (failure != null) failedCloses.add(spider);\\n            }\"\n      ]\n    ]\n  }\n}")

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
