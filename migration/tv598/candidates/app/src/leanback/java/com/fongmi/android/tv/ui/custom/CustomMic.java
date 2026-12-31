package com.fongmi.android.tv.ui.custom;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.PorterDuff;
import android.graphics.Rect;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.util.AttributeSet;
import android.view.KeyEvent;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.appcompat.widget.AppCompatImageView;
import androidx.fragment.app.FragmentActivity;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.github.bassaer.library.MDColor;

import java.util.List;

public class CustomMic extends AppCompatImageView {

    private static final long VOICE_TIMEOUT_MS = 30_000;
    private final Runnable mVoiceTimeout = this::expireRecognition;

    private ActivityResultLauncher<Intent> mLauncher;
    private CustomTextListener mListener;
    private SpeechRecognizer mRecognizer;
    private FragmentActivity mActivity;
    private boolean mAvailable;
    private boolean mListen;
    private boolean mRequestingAudio;
    private boolean mSpeechInFlight;
    private boolean mAcceptAudio;
    private boolean mAudioReady;
    private boolean mHostResumed;
    private boolean mIntentInFlight;
    private boolean mAcceptIntent;
    private String mPendingIntentText;

    private static final String INTENT_IN_FLIGHT = "tv.search.voice.in_flight";
    private static final String ACCEPT_INTENT = "tv.search.voice.accept";
    private static final String PENDING_TEXT = "tv.search.voice.text";

    public CustomMic(@NonNull Context context) {
        super(context);
    }

    public CustomMic(@NonNull Context context, @Nullable AttributeSet attrs) {
        super(context, attrs);
    }

    private boolean isAvailable() {
        return mAvailable;
    }

    private boolean isListen() {
        return mListen;
    }

    private Intent getIntent() {
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        return intent;
    }

    public void setListener(FragmentActivity activity, CustomTextListener listener) {
        mActivity = activity;
        mListener = listener;
        mListener.setDone(this::releaseRecognizer);
        mAvailable = SpeechRecognizer.isRecognitionAvailable(activity);
        initSpeech();
    }

    private void initSpeech() {
        // ActivityResult is delivered to the recreated owner even if the
        // preferred recognition service changed while it was away.
        if (mIntentInFlight || !isAvailable() && hasResolveActivity()) initLauncher();
        else if (!isAvailable()) setVisibility(GONE);
    }

    private boolean hasResolveActivity() {
        return getIntent().resolveActivity(mActivity.getPackageManager()) != null;
    }

    private void initRecognizer() {
        SpeechRecognizer recognizer = SpeechRecognizer.createSpeechRecognizer(mActivity);
        recognizer.setRecognitionListener(new CustomTextListener() {
            @Override
            public void onError(int error) {
                if (recognizer != mRecognizer || !mSpeechInFlight) return;
                if (mHostResumed && liveOwner()) mListener.onError(error);
                else releaseRecognizer();
            }

            @Override
            public void onResults(Bundle results) {
                if (recognizer != mRecognizer || !mSpeechInFlight) return;
                if (mHostResumed && liveOwner()) mListener.onResults(results);
                else releaseRecognizer();
            }
        });
        mRecognizer = recognizer;
    }

    private void initLauncher() {
        FragmentActivity owner = mActivity;
        mLauncher = owner.registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), result -> {
            if (owner != mActivity || !mIntentInFlight) return;
            boolean accept = mAcceptIntent;
            mIntentInFlight = false;
            mAcceptIntent = false;
            if (!accept || !liveOwner() || result.getResultCode() != Activity.RESULT_OK || result.getData() == null) return;
            List<String> texts = result.getData().getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (texts == null || texts.isEmpty() || texts.get(0) == null) return;
            String text = texts.get(0).trim();
            if (text.isEmpty()) return;
            mPendingIntentText = text;
            deliverIntentText();
        });
    }

    private boolean liveOwner() {
        return mActivity != null && !mActivity.isFinishing() && !mActivity.isDestroyed();
    }

    public void start() {
        if (!mHostResumed || !liveOwner() || mIntentInFlight || mPendingIntentText != null) return;
        if (isAvailable()) startRecognizer();
        else launchIntent();
    }

    private void startRecognizer() {
        if (mRequestingAudio || mSpeechInFlight || mAudioReady) return;
        FragmentActivity owner = mActivity;
        mRequestingAudio = true;
        mAcceptAudio = true;
        PermissionUtil.requestAudio(owner, allGranted -> {
            if (mActivity != owner) return;
            boolean accept = mAcceptAudio;
            mRequestingAudio = false;
            mAcceptAudio = false;
            if (accept && allGranted && liveOwner()) {
                mAudioReady = true;
                startGrantedAudio();
            }
        });
    }

    private void startGrantedAudio() {
        if (!mAudioReady || !mHostResumed || !liveOwner()) return;
        mAudioReady = false;
        startListening();
    }

    private void startListening() {
        // Focus and OK can both start voice input. The recognizer is busy until a result or error.
        mSpeechInFlight = true;
        try {
            initRecognizer();
            mRecognizer.startListening(getIntent());
        } catch (RuntimeException ignored) {
            releaseRecognizer();
            return;
        }
        postDelayed(mVoiceTimeout, VOICE_TIMEOUT_MS);
        updateUI(true);
        requestFocus();
    }

    private void expireRecognition() {
        // Android can drop the connection without reporting a result or error.
        if (mSpeechInFlight) releaseRecognizer();
    }

    private void releaseRecognizer() {
        SpeechRecognizer recognizer = mRecognizer;
        mRecognizer = null;
        mSpeechInFlight = false;
        removeCallbacks(mVoiceTimeout);
        updateUI(false);
        if (recognizer == null) return;
        try {
            recognizer.destroy();
        } catch (IllegalArgumentException ignored) {
            // A failed bind can leave Android with a connection it never registered.
        }
    }

    private void launchIntent() {
        if (mLauncher == null || mIntentInFlight) return;
        mIntentInFlight = true;
        mAcceptIntent = true;
        try {
            mLauncher.launch(getIntent());
        } catch (Exception ignored) {
            mIntentInFlight = false;
            mAcceptIntent = false;
        }
    }

    /** Call on actual editor mutation or submission, not framework restoration. */
    public void invalidateInput() {
        mAcceptAudio = false;
        mAudioReady = false;
        mAcceptIntent = false;
        mPendingIntentText = null;
        if (mSpeechInFlight) releaseRecognizer();
        // An outstanding system request remains reserved until its response.
    }

    public void pauseInput() {
        mHostResumed = false;
        if (mSpeechInFlight) releaseRecognizer();
        // Permission prompts and the fallback speech activity may cover the
        // host. Neither may start capture or edit text until it is resumed.
    }

    public void resumeInput() {
        mHostResumed = true;
        deliverIntentText();
        startGrantedAudio();
    }

    private void deliverIntentText() {
        if (!mHostResumed || !liveOwner() || mPendingIntentText == null) return;
        String text = mPendingIntentText;
        mPendingIntentText = null;
        mListener.onResults(text);
    }

    public void saveInputState(Bundle state) {
        state.putBoolean(INTENT_IN_FLIGHT, mIntentInFlight);
        state.putBoolean(ACCEPT_INTENT, mAcceptIntent);
        state.putString(PENDING_TEXT, mPendingIntentText);
    }

    public void restoreInputState(@Nullable Bundle state) {
        if (state == null) return;
        mIntentInFlight = state.getBoolean(INTENT_IN_FLIGHT);
        mAcceptIntent = mIntentInFlight && state.getBoolean(ACCEPT_INTENT);
        mPendingIntentText = mIntentInFlight ? null : state.getString(PENDING_TEXT);
    }

    public void stop() {
        if (mRecognizer == null || !isListen()) return;
        mRecognizer.stopListening();
        updateUI(false);
    }

    public void destroy() {
        mActivity = null;
        mHostResumed = false;
        mRequestingAudio = false;
        mIntentInFlight = false;
        invalidateInput();
        releaseRecognizer();
        if (mLauncher != null) {
            mLauncher.unregister();
            mLauncher = null;
        }
    }

    private void updateUI(boolean listening) {
        mListen = listening;
        if (listening) {
            startAnimation(ResUtil.getAnim(R.anim.flicker));
            setColorFilter(MDColor.RED_500, PorterDuff.Mode.SRC_IN);
        } else {
            clearAnimation();
            setColorFilter(MDColor.WHITE, PorterDuff.Mode.SRC_IN);
        }
    }

    private boolean onBackKey(KeyEvent event) {
        if (!isListen() || !KeyUtil.isBackKey(event)) return false;
        stop();
        return true;
    }

    @Override
    protected void onFocusChanged(boolean gainFocus, int direction, @Nullable Rect previouslyFocusedRect) {
        super.onFocusChanged(gainFocus, direction, previouslyFocusedRect);
        if (gainFocus && isAvailable()) start();
        else if (!gainFocus) {
            if (mHostResumed && mRequestingAudio) mAcceptAudio = false;
            stop();
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (onBackKey(event)) return true;
        return super.dispatchKeyEvent(event);
    }
}
