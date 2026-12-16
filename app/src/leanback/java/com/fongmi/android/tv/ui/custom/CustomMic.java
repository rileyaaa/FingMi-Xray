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
        if (isAvailable()) return;
        if (hasResolveActivity()) initLauncher();
        else setVisibility(GONE);
    }

    private boolean hasResolveActivity() {
        return getIntent().resolveActivity(mActivity.getPackageManager()) != null;
    }

    private void initRecognizer() {
        SpeechRecognizer recognizer = SpeechRecognizer.createSpeechRecognizer(mActivity);
        recognizer.setRecognitionListener(new CustomTextListener() {
            @Override
            public void onError(int error) {
                if (recognizer == mRecognizer && mSpeechInFlight) mListener.onError(error);
            }

            @Override
            public void onResults(Bundle results) {
                if (recognizer == mRecognizer && mSpeechInFlight) mListener.onResults(results);
            }
        });
        mRecognizer = recognizer;
    }

    private void initLauncher() {
        mLauncher = mActivity.registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), result -> {
            if (result.getResultCode() != Activity.RESULT_OK || result.getData() == null) return;
            List<String> texts = result.getData().getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (texts != null && !texts.isEmpty()) mListener.onResults(texts.get(0));
        });
    }

    public void start() {
        if (mActivity == null) return;
        if (isAvailable()) startRecognizer();
        else launchIntent();
    }

    private void startRecognizer() {
        if (mRequestingAudio || mSpeechInFlight) return;
        FragmentActivity owner = mActivity;
        mRequestingAudio = true;
        PermissionUtil.requestAudio(owner, allGranted -> {
            if (mActivity != owner) return;
            mRequestingAudio = false;
            if (allGranted && !owner.isFinishing() && !owner.isDestroyed()) startListening();
        });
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
        try {
            if (mLauncher == null) return;
            mLauncher.launch(getIntent());
        } catch (Exception ignored) {
        }
    }

    public void stop() {
        if (mRecognizer == null || !isListen()) return;
        mRecognizer.stopListening();
        updateUI(false);
    }

    public void destroy() {
        mActivity = null;
        mRequestingAudio = false;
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
        else if (!gainFocus) stop();
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (onBackKey(event)) return true;
        return super.dispatchKeyEvent(event);
    }
}
