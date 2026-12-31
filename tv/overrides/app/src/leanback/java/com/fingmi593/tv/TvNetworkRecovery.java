package com.fingmi593.tv;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.RouteInfo;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;

import com.fingmi593.policy.NetworkObservation;
import com.fingmi593.policy.ScreenWake;
import com.fingmi593.policy.WarmResume;

import java.lang.ref.WeakReference;
import java.net.Inet4Address;
import java.net.Inet6Address;
import java.net.InetAddress;
import java.util.Set;
import java.util.TreeSet;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.Supplier;

/** Attach only to the resumed Leanback activity. No boot listener, keepalive or process restart. */
public final class TvNetworkRecovery {
    private static final long LONG_BACKGROUND = 90_000;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final WarmResume POLICY = new WarmResume(LONG_BACKGROUND);
    private static final ScreenWake SCREEN = new ScreenWake();
    private static final NetworkObservation<Network> NETWORK = new NetworkObservation<>();
    private static final long TERMINAL_WAKE_WINDOW = 12_000;
    private static final long FOREGROUND_LOSS_WINDOW = 12_000;
    private static final long LOSS_CONFIRM_WINDOW = 850;
    private static final int SCREEN_WAKE_RECHECKS = 3;
    private static final long[] STABILITY = {350, 1200, 3500};
    private static Activity current;
    private static WarmResume.Surface currentSurface;
    private static WarmResume.Surface exitedByBack;
    private static ConnectivityManager manager;
    private static ConnectivityManager.NetworkCallback callback;
    private static RetiringMonitor retiringMonitor;

    private record RetiringMonitor(ConnectivityManager manager, ConnectivityManager.NetworkCallback callback) {}
    private static BroadcastReceiver screenReceiver;
    private static Activity receiverOwner;
    private static Runnable pendingScreen;
    private static Runnable recovery;
    @FunctionalInterface public interface HomeRefresh { void run(Consumer<Boolean> completion); }
    private static HomeRefresh homeRefresh;
    private static Object homeAttempt;
    private static Runnable homeTimeout;
    private static BooleanSupplier ready;
    private static BooleanSupplier returnedHome;
    private static Supplier<MediaAttempt> foregroundVideo;
    private static ForegroundLoss foregroundLoss;
    private static VideoLossHint pendingVideoLoss;
    private static RecordedVideoLoss recordedVideoLoss;
    private static boolean defaultReturnedAfterVideoLoss;
    private static Object foregroundVisibility = new Object();

    /** The already playing TV item, not a URL or a user credential. */
    public record MediaAttempt(Object player, Object item, String playback, long attempt) {
        boolean same(MediaAttempt other) {
            return other != null && player != null && player == other.player && item != null && item == other.item
                    && playback != null && playback.equals(other.playback) && attempt == other.attempt;
        }
    }

    private record ForegroundLoss(MediaAttempt session, long at) {}
    private record VideoLossHint(Network network, MediaAttempt session, Object visibility, long at) {}
    // Avoid retaining old MediaItem/Player objects once an episode has changed.
    private record RecordedVideoLoss(Network network, String playback, long attempt) {
        boolean spent(MediaAttempt current) {
            return playback.equals(current.playback()) && attempt == current.attempt();
        }
    }

    /** One short foreground-only authorization; holds no Activity or source URL. */
    public static final class ForegroundPermit {
        private final MediaAttempt session;
        private final Object visibility;
        private final long at;

        private ForegroundPermit(MediaAttempt session, Object visibility, long at) {
            this.session = session;
            this.visibility = visibility;
            this.at = at;
        }

        public boolean matches(MediaAttempt current) { return session.same(current); }
    }
    private static long epoch;
    private static Object visit = new Object();
    private static int registration;
    private static Runnable pendingLoss, pendingSample, pendingManager;
    private static boolean monitorBlocked, networkSampled;
    private static long wakeAt = -1;
    private static WeakReference<Activity> interruptedOwner = new WeakReference<>(null);
    private static long interruptedUntil;
    private static boolean pendingWakeSignal;
    private static boolean initialInteractivePending, initialBack;
    private static long backgroundAt = -1;
    private static WarmResume.Surface backgroundSurface;

    private TvNetworkRecovery() {}

    // Never retain a local playback transport across pause, owner change, or screen-off.
    static Object liveVisit(Activity host) {
        if (host == null || host != current || receiverOwner != host || currentSurface != WarmResume.Surface.LIVE
                || monitorBlocked || callback == null || manager == null || pendingLoss != null
                || NETWORK.network() == null || !SCREEN.isInteractive() || !isInteractive()) return null;
        try {
            Network active = manager.getActiveNetwork();
            if (!NETWORK.network().equals(active)) return null;
            if (!NETWORK.matchesKnownShape(linkIdentity(manager.getLinkProperties(active)))) return null;
            return active.equals(manager.getActiveNetwork()) ? visit : null;
        } catch (RuntimeException unavailable) {
            return null;
        }
    }

    public static boolean isQuickHomeReturn() {
        return exitedByBack == WarmResume.Surface.HOME && current == null
                && POLICY.quickHomeReturn(SystemClock.elapsedRealtime());
    }

    public static void resumed(Activity activity, WarmResume.Surface surface, BooleanSupplier isReady, Runnable refresh) {
        resumed(activity, surface, isReady, refresh, null);
    }

    public static void resumed(Activity activity, WarmResume.Surface surface, BooleanSupplier isReady, Runnable refresh,
                               BooleanSupplier newHomePublished) {
        resumed(activity, surface, isReady, refresh, newHomePublished, null, null);
    }

    public static void resumedVideo(Activity activity, BooleanSupplier isReady, Runnable refresh,
                                    Supplier<MediaAttempt> currentVideo) {
        resumed(activity, WarmResume.Surface.VIDEO, isReady, refresh, null, currentVideo, null);
    }

    public static void resumedHome(Activity activity, BooleanSupplier isReady, HomeRefresh refresh, BooleanSupplier published) {
        resumed(activity, WarmResume.Surface.HOME, isReady, null, published, null, refresh);
    }

    private static void resumed(Activity activity, WarmResume.Surface surface, BooleanSupplier isReady, Runnable refresh,
                                BooleanSupplier newHomePublished, Supplier<MediaAttempt> currentVideo, HomeRefresh confirmedHome) {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        if (current != null && current != activity) POLICY.leave(currentSurface, SystemClock.elapsedRealtime());
        unregister();
        if (surface == WarmResume.Surface.HOME && isQuickHomeReturn()) returnedHome = newHomePublished;
        if (interruptedOwner.get() != activity) interruptedOwner.clear();
        current = activity;
        currentSurface = surface;
        recovery = refresh;
        homeRefresh = confirmedHome;
        ready = isReady;
        foregroundVideo = currentVideo;
        final int token = ++registration;
        boolean interactive = isInteractive();
        if (!interactive) returnedHome = null;
        SCREEN.attach(token,interactive);
        attachManager(token, 0);
        initialInteractivePending = !interactive;
        observeScreen(token);
        boolean back = exitedByBack == surface;
        if (back) exitedByBack = null;
        long now = SystemClock.elapsedRealtime();
        if (back || (backgroundSurface == surface && backgroundAt >= 0 && now - backgroundAt >= LONG_BACKGROUND))
            wakeAt = now;
        backgroundAt = -1;
        backgroundSurface = null;
        if (interactive) enterInteractive(back);
        else initialBack = back;
        // SCREEN_ON may precede registration. Recheck a delayed power sample only
        // for this foreground attachment, without synthesizing a wake broadcast.
        // A failed receiver registration must not disable foreground power samples.
        if (initialInteractivePending) afterWake(token, 0);
    }

    // Some TVs resume before the connectivity service can be looked up. Failure
    // is not a network transition. Bind only for this owner and never poll.
    private static void attachManager(int token, int attempt) {
        if (callback != null || monitorBlocked || pendingManager != null || token != registration
                || current == null || current.isDestroyed() || current.isFinishing()) return;
        if (!finishRetiringMonitor()) {
            // Reuse the bounded foreground budget without adding a second callback.
            if (!monitorBlocked) retryManager(token, attempt);
            return;
        }
        if (manager == null) {
            try {
                manager = (ConnectivityManager) current.getSystemService(Context.CONNECTIVITY_SERVICE);
            } catch (SecurityException denied) {
                monitorBlocked = true;
            } catch (RuntimeException unavailable) {
                // Treat transient framework failure exactly like an absent service.
            }
            if (manager == null) {
                returnedHome = null;
                if (!monitorBlocked) retryManager(token, attempt);
                return;
            }
            // Service lookup and callback registration can recover at different times.
            // Give registration its own bounded budget once, never on a registration retry.
            attempt = 0;
        }
        observeHint(false);
        // Capture the playing Media3 item on the main-thread callback itself,
        // not in a second queued task that could see a different episode.
        final boolean foregroundCallbackOnMain = foregroundVideo != null && Build.VERSION.SDK_INT >= 26;
        callback = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network network) {
                // An explicit new default invalidates only an unconfirmed loss hint.
                if (foregroundCallbackOnMain && registration == token && this == callback && !monitorBlocked)
                    clearVideoLossHint();
                changed(token, this);
            }
            @Override public void onLost(Network network) {
                if (foregroundCallbackOnMain && registration == token && current != null
                        && this == callback && !monitorBlocked) rememberForegroundLossHint(network);
                changed(token, this);
            }
            @Override public void onLinkPropertiesChanged(Network network, LinkProperties properties) { changed(token, this); }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities capabilities) { changed(token, this); }
        };
        try {
            if (foregroundCallbackOnMain) manager.registerDefaultNetworkCallback(callback, MAIN);
            else manager.registerDefaultNetworkCallback(callback);
        } catch (SecurityException denied) {
            callback = null;
            monitorBlocked = true;
        } catch (RuntimeException unavailable) {
            // A transient registration failure can outlast the last recovery
            // sample. Retire this exact callback before allowing another one.
            try {
                manager.unregisterNetworkCallback(callback);
            } catch (IllegalArgumentException notRegistered) {
                // The framework rejected the registration before attaching it.
            } catch (RuntimeException uncertain) {
                monitorBlocked = true; // Keep it for teardown; never add a second monitor.
                return;
            }
            callback = null;
            retryManager(token, attempt);
        }
    }

    private static void retryManager(int token, int attempt) {
        if (!SCREEN.isInteractive() || attempt >= STABILITY.length) return;
        pendingManager = () -> {
            pendingManager = null;
            if (registration != token || !SCREEN.isInteractive() || current == null
                    || current.isDestroyed() || current.isFinishing()) return;
            if (!isInteractive()) {
                retryManager(token, attempt + 1);
                return;
            }
            attachManager(token, attempt + 1);
            if (manager != null) begin();
        };
        MAIN.postDelayed(pendingManager, STABILITY[attempt]);
    }

    private static void cancelManagerRetry() {
        if (pendingManager != null) MAIN.removeCallbacks(pendingManager);
        pendingManager = null;
    }

    // A TV may delay onPause until after a replacement Activity resumes.
    // Record the first suspension while its owner is still current.
    private static void suspendCurrent() {
        retireHomeAttempt();
        retireForegroundVideo();
        visit = new Object();
        if (backgroundAt < 0) {
            backgroundAt = SystemClock.elapsedRealtime();
            backgroundSurface = currentSurface;
        }
        POLICY.leave(currentSurface, backgroundAt);
    }

    public static void paused(Activity activity) {
        if (current != activity) return;
        suspendCurrent();
        unregister();
        recovery = null;
        homeRefresh = null;
        ready = null;
        current = null;
        currentSurface = null;
    }

    public static void ordinaryBack(Activity activity) {
        if (current == activity) exitedByBack = currentSurface;
    }

    /** A real configuration or playback binding completion may resume an expired foreground ticket. */
    public static void ownerReady(Activity activity) {
        if (current != activity || activity.isFinishing() || activity.isDestroyed()) return;
        if (confirmLateWake(registration)) return;
        if (manager == null && SCREEN.isInteractive() && isInteractive()) attachManager(registration, 0);
        begin();
    }

    /** True only for the same attached TV owner with independently observed default-network loss. */
    public static boolean deferTerminalNetworkError(Activity activity) {
        if (current != activity || activity.isFinishing() || activity.isDestroyed() || manager == null
                || initialInteractivePending) return false;
        try {
            if (manager.getActiveNetwork() != null) return false;
            long now = SystemClock.elapsedRealtime();
            if (SCREEN.isInteractive() && isInteractive()) {
                if (wakeAt < 0 || now - wakeAt > TERMINAL_WAKE_WINDOW || !POLICY.requestForegroundRecovery(currentSurface)) return false;
            } else if (SCREEN.isInteractive()) {
                // A platform power hint alone, without an observed screen-off, is not a wake receipt.
                return false;
            }
            // Wi-Fi can already be back on the second sample. With no identity
            // change and no pending loss grace, there may be no callback to re-arm us.
            if (observe(true) != null) begin();
            // SCREEN_OFF may reach us before onPause. A quick reattach can miss both
            // SCREEN_ON and the same Wi-Fi returning while the receiver is detached.
            if (!SCREEN.isInteractive() && interruptedOwner.get() != activity) {
                interruptedOwner = new WeakReference<>(activity);
                interruptedUntil = now + TERMINAL_WAKE_WINDOW;
            }
            return true;
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static void unregister() {
        retireHomeAttempt();
        retireForegroundVideo();
        foregroundVideo = null;
        recordedVideoLoss = null;
        defaultReturnedAfterVideoLoss = false;
        visit = new Object();
        returnedHome = null;
        wakeAt = -1;
        pendingWakeSignal = false;
        clearInitialInteractive();
        ++registration;
        SCREEN.detach();
        cancelManagerRetry();
        cancelLoss();
        cancelSample();
        if (pendingScreen!=null) {
            MAIN.removeCallbacks(pendingScreen);
            pendingScreen=null;
        }
        if (screenReceiver!=null && receiverOwner!=null) {
            try {receiverOwner.unregisterReceiver(screenReceiver);}
            catch (RuntimeException ignored) {}
        }
        screenReceiver=null;
        receiverOwner=null;
        if (callback != null && manager != null) {
            // The registration token has already retired this callback's work.
            // Keep only its exact release handle if the framework cannot confirm removal.
            retiringMonitor = new RetiringMonitor(manager, callback);
            finishRetiringMonitor();
        }
        callback = null;
        manager = null;
        monitorBlocked = false;
    }

    private static boolean finishRetiringMonitor() {
        var old = retiringMonitor;
        if (old == null) return true;
        try {
            old.manager().unregisterNetworkCallback(old.callback());
        } catch (IllegalArgumentException notRegistered) {
            // As during registration failure, the exact callback is already absent.
        } catch (SecurityException denied) {
            monitorBlocked = true;
            return false;
        } catch (RuntimeException uncertain) {
            return false;
        }
        retiringMonitor = null;
        return true;
    }

    private static void clearInitialInteractive() {
        if (initialInteractivePending && pendingScreen != null) {
            MAIN.removeCallbacks(pendingScreen);
            pendingScreen = null;
        }
        initialInteractivePending = false;
        initialBack = false;
    }

    private static boolean isInteractive() {
        try {
            PowerManager power = current == null ? null : current.getSystemService(PowerManager.class);
            return power != null && power.isInteractive();
        } catch (RuntimeException unavailable) {
            // A binder failure cannot confirm a wake or authorize work on this sample.
            return false;
        }
    }

    private static void observeScreen(int token) {
        IntentFilter filter=new IntentFilter();
        filter.addAction(Intent.ACTION_SCREEN_OFF);
        filter.addAction(Intent.ACTION_SCREEN_ON);
        var receiver=new BroadcastReceiver() {
            @Override public void onReceive(Context context,Intent intent) {
                if(!SCREEN.active(token) || registration!=token || current==null) return;
                if(Intent.ACTION_SCREEN_OFF.equals(intent.getAction())) {
                    returnedHome = null;
                    clearInitialInteractive();
                    cancelSample();
                    cancelManagerRetry();
                    pendingWakeSignal = false;
                    if(pendingScreen!=null) MAIN.removeCallbacks(pendingScreen);
                    pendingScreen=null;
                    if (SCREEN.observe(token,false)==ScreenWake.Change.SUSPENDED) suspendCurrent();
                } else if(Intent.ACTION_SCREEN_ON.equals(intent.getAction())) {
                    clearInitialInteractive();
                    if (!SCREEN.isInteractive()) pendingWakeSignal = true;
                    afterWake(token,0);
                }
            }
        };
        try {
            if(Build.VERSION.SDK_INT>=33) current.registerReceiver(receiver,filter,Context.RECEIVER_NOT_EXPORTED);
            else current.registerReceiver(receiver,filter);
            screenReceiver=receiver;
            receiverOwner=current;
        } catch(RuntimeException ignored) { /* Android onResume still handles ordinary devices. */ }
    }

    private static void afterWake(int token,int attempt) {
        if(!SCREEN.active(token) || registration!=token || current==null || SCREEN.isInteractive()) return;
        if(pendingScreen!=null) MAIN.removeCallbacks(pendingScreen);
        pendingScreen=null;
        if(!isInteractive()) {
            if(attempt<SCREEN_WAKE_RECHECKS) {
                pendingScreen=() -> afterWake(token,attempt+1);
                MAIN.postDelayed(pendingScreen,200L*(attempt+1));
            }
            return;
        }
        if (initialInteractivePending) {
            enterInteractive(false); // Keep ordinary Back / long idle eligibility, not displayWoke on cold start.
            return;
        }
        if(SCREEN.observe(token,true)==ScreenWake.Change.WOKE) {
            pendingWakeSignal = false;
            backgroundAt = -1;
            backgroundSurface = null;
            wakeAt = SystemClock.elapsedRealtime();
            POLICY.displayWoke();
            if (callback == null && !monitorBlocked) attachManager(token, 0);
            else observeHint(false);
            enterInteractive(false);
        }
    }

    // Both a current owner's binding/configuration and a network signal can arrive
    // after the bounded screen checks. Neither establishes a wake without SCREEN_ON.
    private static boolean confirmLateWake(int token) {
        if (!pendingWakeSignal || pendingScreen != null || SCREEN.isInteractive()) return false;
        afterWake(token, SCREEN_WAKE_RECHECKS);
        return SCREEN.isInteractive();
    }

    private static void changed(int token, ConnectivityManager.NetworkCallback source) {
        MAIN.post(() -> {
            if (registration != token || current == null || source != callback || monitorBlocked) return;
            if (confirmLateWake(token)) return;
            observeHint(true);
            if (initialInteractivePending) begin();
        });
    }

    private static Runnable lossConfirmation;

    private static void clearVideoLossHint() {
        pendingVideoLoss = null;
        if (lossConfirmation != null) MAIN.removeCallbacks(lossConfirmation);
        lossConfirmation = null;
    }

    private static void rememberForegroundLossHint(Network lost) {
        if (lost == null || current == null || !foregroundVideoOwner(current) || !lost.equals(NETWORK.network())) return;
        try {
            MediaAttempt attempt = foregroundVideo.get();
            if (attempt == null || !attempt.same(attempt)) return;
            // ConnectivityManager callbacks permit stale synchronous queries.
            // Keep the exact item at delivery, then verify on the next sample.
            clearVideoLossHint();
            VideoLossHint hint = new VideoLossHint(lost, attempt, foregroundVisibility, SystemClock.elapsedRealtime());
            pendingVideoLoss = hint;
            // The queued default query may still see the lost network. If no
            // further callback arrives before reconnection, take one independent
            // sample inside the existing confirmation window. Never retry here.
            lossConfirmation = () -> {
                if (pendingVideoLoss != hint) return;
                lossConfirmation = null;
                try {
                    if (manager != null) confirmForegroundLoss(manager.getActiveNetwork());
                } catch (RuntimeException unavailable) {
                    clearVideoLossHint();
                }
            };
            MAIN.postDelayed(lossConfirmation, STABILITY[0]);
        } catch (RuntimeException ignored) { /* No item proof from a failed sample. */ }
    }

    private static void confirmForegroundLoss(Network active) {
        VideoLossHint hint = pendingVideoLoss;
        if (hint == null) return;
        long age = SystemClock.elapsedRealtime() - hint.at();
        if (current == null || hint.visibility() != foregroundVisibility || !hint.network().equals(NETWORK.network())
                || age < 0 || age > LOSS_CONFIRM_WINDOW || !foregroundVideoOwner(current)) {
            clearVideoLossHint();
            return;
        }
        // A query just after onLost can still name the very same old default.
        // It grants nothing; the next real no-default sample may confirm it
        // within the existing deadline. A different active default is a handover.
        if (hint.network().equals(active)) return;
        clearVideoLossHint();
        if (active != null) return;
        try {
            var last = recordedVideoLoss;
            boolean restored = defaultReturnedAfterVideoLoss;
            defaultReturnedAfterVideoLoss = false;
            MediaAttempt attempt = foregroundVideo.get();
            if (!hint.session().same(attempt)) return;
            // Neither a duplicate callback during one continuous outage nor
            // a metadata-only update can grant another retry to the same item.
            if (last != null && hint.network().equals(last.network())
                    && (!restored || last.spent(attempt))) return;
            recordedVideoLoss = new RecordedVideoLoss(hint.network(), attempt.playback(), attempt.attempt());
            foregroundLoss = new ForegroundLoss(attempt, hint.at());
        } catch (RuntimeException ignored) { /* No recovery authority without the exact owner sample. */ }
    }

    private static void retireForegroundVideo() {
        clearVideoLossHint();
        foregroundLoss = null;
        foregroundVisibility = new Object();
    }

    public static void lostVideoFocus(Activity activity) {
        if (current == activity && currentSurface == WarmResume.Surface.VIDEO) retireForegroundVideo();
    }

    private static boolean foregroundVideoOwner(Activity activity) {
        return current == activity && currentSurface == WarmResume.Surface.VIDEO && !activity.isFinishing()
                && !activity.isDestroyed() && foregroundVideo != null && manager != null && !initialInteractivePending
                && SCREEN.isInteractive() && isInteractive() && activity.hasWindowFocus();
    }

    private static boolean withinForegroundLoss(long at, long now) {
        return now >= at && now - at <= FOREGROUND_LOSS_WINDOW;
    }

    public static ForegroundPermit deferForegroundNetworkError(Activity activity) {
        if (!foregroundVideoOwner(activity)) return null;
        if (pendingVideoLoss != null) {
            // The player can report the error before the queued network sample.
            try { confirmForegroundLoss(manager.getActiveNetwork()); }
            catch (RuntimeException unavailable) { clearVideoLossHint(); }
        }
        ForegroundLoss loss = foregroundLoss;
        if (loss == null) return null;
        // Consume before scheduling. The player independently requires the
        // same installed source, a typed transient error and existing play intent.
        foregroundLoss = null;
        try {
            if (!withinForegroundLoss(loss.at(), SystemClock.elapsedRealtime())
                    || !loss.session().same(foregroundVideo.get()) || !POLICY.requestForegroundRecovery(currentSurface)) return null;
            ForegroundPermit permit = new ForegroundPermit(loss.session(), foregroundVisibility, loss.at());
            if (observe(true) != null) begin();
            return permit;
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    public static boolean canRetryForegroundNetwork(Activity activity, ForegroundPermit permit) {
        if (permit == null || permit.visibility != foregroundVisibility || !foregroundVideoOwner(activity)
                || !withinForegroundLoss(permit.at, SystemClock.elapsedRealtime())) return false;
        try {
            return manager.getActiveNetwork() != null && permit.matches(foregroundVideo.get());
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    // Lifecycle and network callbacks run on the UI thread. A failed framework
    // sample is neither proof of a lost network nor permission to refresh.
    private static void observeHint(boolean run) {
        try {
            observe(run);
        } catch (SecurityException denied) {
            returnedHome = null;
            cancelSample();
        } catch (RuntimeException unavailable) {
            returnedHome = null;
            // With no prior default, initial attachment is not a handover.
            if (pendingSample != null || !SCREEN.isInteractive() || (!run && NETWORK.network() == null)) return;
            int token = registration;
            pendingSample = () -> {
                pendingSample = null;
                if (registration != token || current == null || current.isDestroyed()
                        || current.isFinishing() || !SCREEN.isInteractive()) return;
                try { observe(true); }
                catch (RuntimeException ignored) { /* Wait for another actual signal. */ }
            };
            MAIN.postDelayed(pendingSample, STABILITY[0]);
        }
    }

    private static void cancelSample() {
        if (pendingSample == null) return;
        MAIN.removeCallbacks(pendingSample);
        pendingSample = null;
    }

    private static Network observe(boolean run) {
        if (manager == null) return null;
        Network available = manager.getActiveNetwork();
        confirmForegroundLoss(available);
        var links = available == null ? null : linkIdentity(manager.getLinkProperties(available));
        if (links == null) returnedHome = null;
        cancelSample();
        if (run && available == null && NETWORK.network() != null) {
            if (pendingLoss == null) {
                int token = registration;
                pendingLoss = () -> {
                    pendingLoss = null;
                    if (registration != token || current == null) return;
                    observeHint(false);
                    begin();
                };
                MAIN.postDelayed(pendingLoss, LOSS_CONFIRM_WINDOW);
            }
            return null;
        }
        // A quick return to the same Network is not a new epoch, but an existing
        // recovery may have exhausted its last attempt while the network was absent.
        boolean returnedDuringLoss = available != null && pendingLoss != null;
        if (available != null) {
            cancelLoss();
            if (recordedVideoLoss != null && !defaultReturnedAfterVideoLoss) {
                try {
                    defaultReturnedAfterVideoLoss = available.equals(manager.getActiveNetwork());
                } catch (RuntimeException unavailable) {
                    // Do not re-arm without confirmation or change the existing recovery sample.
                }
            }
        }
        boolean changed=NETWORK.submit(available,links);
        // A delayed first service lookup is the cold baseline, not a handover.
        if (changed && (networkSampled || run)) {
            visit = new Object();
            returnedHome = null;
            POLICY.networkChanged(++epoch, networkSampled);
        }
        networkSampled = true;
        if (run && (changed || returnedDuringLoss)) begin();
        return available;
    }

    private static void cancelLoss() {
        if (pendingLoss == null) return;
        MAIN.removeCallbacks(pendingLoss);
        pendingLoss = null;
    }

    private static NetworkObservation.Shape linkIdentity(LinkProperties property) {
        if (property == null) return null;
        Set<String> dns = new TreeSet<>();
        Set<String> defaults = new TreeSet<>();
        for (InetAddress address : property.getDnsServers()) dns.add(address.getHostAddress());
        for (RouteInfo route : property.getRoutes()) {
            InetAddress gateway=route.getGateway();
            if (NetworkObservation.isMeaningfulDefaultRoute(route.isDefaultRoute(),gateway!=null && gateway.isLinkLocalAddress())) {
                defaults.add(route.getDestination()+":"+(gateway==null ? "" : gateway.getHostAddress()));
            }
        }
        // DHCP and temporary privacy addresses rotate on a healthy link. Keep
        // family availability only, not the addresses or their enumeration order.
        boolean ipv4 = false, ipv6 = false;
        for (LinkAddress link : property.getLinkAddresses()) {
            InetAddress address = link.getAddress();
            if (address.isAnyLocalAddress() || address.isLoopbackAddress()
                    || address.isLinkLocalAddress() || address.isMulticastAddress()) continue;
            if (address instanceof Inet4Address) ipv4 = true;
            if (address instanceof Inet6Address) ipv6 = true;
        }
        return new NetworkObservation.Shape(dns,defaults,property.getInterfaceName(),ipv4,ipv6);
    }

    private static void begin() {
        // A confirmed screen can owe recovery even if the next power read fails.
        // renew() samples power before touching the owner and has bounded retries.
        if (current != null && (SCREEN.isInteractive() || (initialInteractivePending && isInteractive())))
            enterInteractive(false);
    }

    // Use the sample that confirmed this attachment or wake. A second, lagging
    // sample here would discard the event. renew() still checks power before work.
    private static void enterInteractive(boolean back) {
        if (current == null) return;
        if (initialInteractivePending) {
            // First attachment may miss SCREEN_ON. Establish a foreground baseline, not a wake receipt.
            if ((receiverOwner != null && receiverOwner != current) || !SCREEN.active(registration)
                    || current.isFinishing() || current.isDestroyed()) return;
            SCREEN.attach(registration, true);
            if (callback == null && !monitorBlocked) attachManager(registration, 0);
            back |= initialBack;
            clearInitialInteractive();
        } else if (!SCREEN.isInteractive()) return;
        long now = SystemClock.elapsedRealtime();
        WarmResume.Ticket ticket = POLICY.enter(currentSurface, now, back, hasInterruptedRetry(now));
        if (ticket != null) MAIN.postDelayed(() -> renew(ticket, 0), STABILITY[0]);
    }

    private static boolean hasInterruptedRetry(long now) {
        if (now >= interruptedUntil) interruptedOwner.clear();
        return current != null && interruptedOwner.get() == current;
    }

    private static void renew(WarmResume.Ticket ticket, int attempt) {
        if (!POLICY.accepts(ticket) || current == null || current.isDestroyed() || current.isFinishing()) return;
        if (!SCREEN.isInteractive()) return;
        if (ticket.trigger() == WarmResume.Trigger.OWNER_RETRY && !hasInterruptedRetry(SystemClock.elapsedRealtime())) {
            POLICY.finish(ticket, false);
            return;
        }
        if (!isInteractive()) {
            returnedHome = null;
            // A power sample may lag a warm return; it is not a screen-off broadcast.
            retry(ticket, attempt);
            return;
        }
        try {
            if (ready == null || !ready.getAsBoolean()) { retry(ticket, attempt); return; }
            // A queued callback can lag a default-network or DNS/route change on the
            // same Network. Recheck the full identity before spending this ticket.
            // observe() also arms loss grace when onLost has not arrived yet.
            if (observe(true) == null) {
                if (POLICY.accepts(ticket)) retry(ticket, attempt);
                return;
            }
            // Host callbacks apply source/player-specific recovery; the Android adapter owns timing only.
            if (POLICY.accepts(ticket) && (recovery != null || homeRefresh != null)) {
                // Consume at most the duplicate Back refresh, never a wake or a new network.
                BooleanSupplier published = returnedHome;
                returnedHome = null;
                if (ticket.trigger() != WarmResume.Trigger.WARM_REENTRY || published == null
                        || !published.getAsBoolean()) {
                    if (currentSurface == WarmResume.Surface.HOME && homeRefresh != null) {
                        refreshHome(ticket, attempt);
                        return; // Starting I/O is not a successful source receipt.
                    }
                    recovery.run();
                }
                if (POLICY.finish(ticket, true)) interruptedOwner.clear();
            }
        } catch (RuntimeException | LinkageError ignored) {
            returnedHome = null;
            retry(ticket, attempt);
        }
    }

    private static void retireHomeAttempt() {
        homeAttempt = null;
        if (homeTimeout != null) MAIN.removeCallbacks(homeTimeout);
        homeTimeout = null;
    }

    private static void refreshHome(WarmResume.Ticket ticket, int attempt) {
        retireHomeAttempt();
        Object operation = new Object();
        Activity owner = current;
        homeAttempt = operation;
        Consumer<Boolean> done = success -> {
            if (homeAttempt != operation) return;
            retireHomeAttempt();
            if (current != owner || owner.isFinishing() || owner.isDestroyed() || !POLICY.accepts(ticket)) return;
            if (Boolean.TRUE.equals(success)) {
                if (POLICY.finish(ticket, true)) interruptedOwner.clear();
            } else retry(ticket, attempt);
        };
        // RESULT has a 30-second deadline; cover a superseded callback as well.
        homeTimeout = () -> done.accept(false);
        MAIN.postDelayed(homeTimeout, 35_000);
        try { homeRefresh.run(done); }
        catch (RuntimeException | LinkageError failure) { done.accept(false); }
    }

    private static void retry(WarmResume.Ticket ticket, int attempt) {
        if (attempt + 1 < STABILITY.length) {
            MAIN.postDelayed(() -> renew(ticket, attempt + 1), STABILITY[attempt + 1]);
        } else {
            returnedHome = null;
            POLICY.finish(ticket, false); // leave recovery pending for next bounded foreground opportunity
        }
    }
}
