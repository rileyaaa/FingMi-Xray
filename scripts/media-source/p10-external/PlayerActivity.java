package org.fingmi593.p10atlas;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.VideoView;

/** Own, permission-free playback fixture. Never dereferences the incoming URI. */
public final class PlayerActivity extends Activity {
    private final Handler main=new Handler(Looper.getMainLooper());
    private VideoView video;
    private boolean ready;
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        setResult(RESULT_CANCELED);
        Intent i=getIntent();
        try {
            if(i==null||!Contract.admit(getCallingPackage(),i.getAction(),i.getDataString(),i.getType(),
                    i.getBooleanExtra("return_result",false),i.getStringExtra("title"),i.getStringArrayExtra("headers"))) {
                finish();return;
            }
        } catch(RuntimeException e) { finish();return; }
        video=new VideoView(this);
        var root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.addView(video,new LinearLayout.LayoutParams(-1,0,1));
        var status=new TextView(this);status.setText("P10 Waiting for fixture");root.addView(status);
        var choices=Contract.Choice.values();
        var buttons=new Button[choices.length];
        for(int n=0;n<choices.length;n++){
            var choice=choices[n];var button=new Button(this);buttons[n]=button;
            button.setAllCaps(false);button.setText(choice.label);button.setId(View.generateViewId());
            button.setEnabled(false);button.setOnClickListener(v->returnChoice(choice));root.addView(button);
        }
        for(int n=0;n<buttons.length;n++){
            buttons[n].setNextFocusUpId(buttons[Math.max(0,n-1)].getId());
            buttons[n].setNextFocusDownId(buttons[Math.min(buttons.length-1,n+1)].getId());
        }
        setContentView(root);
        int res=getResources().getIdentifier("p10_control","raw",getPackageName());
        if(res==0){finish();return;}
        long deadline=SystemClock.elapsedRealtime()+9500;
        video.setFocusable(false);
        video.setOnErrorListener((p,w,e)->{finish();return true;});
        video.setOnPreparedListener(p->{p.setVolume(0,0);video.start();});
        video.setVideoURI(Uri.parse("android.resource://"+getPackageName()+"/"+res));
        main.post(new Runnable(){
            @Override public void run(){
                if(isDestroyed()||isFinishing())return;
                if(video.isPlaying()&&video.getCurrentPosition()>=300) {
                    ready=true;status.setText("P10 Fixture playing");
                    for(Button button:buttons)button.setEnabled(true);
                    buttons[0].requestFocus();
                } else if(SystemClock.elapsedRealtime()<deadline) main.postDelayed(this,120);
                else finish();
            }
        });
    }

    private void returnChoice(Contract.Choice mode) {
        if(!ready||isFinishing()||!hasWindowFocus())return;
        ready=false;
        var result=new Intent().putExtra("end_by","user");
        Number p=Contract.position(mode);
        if(p instanceof Integer value)result.putExtra("position",value.intValue());
        else if(p instanceof Long value)result.putExtra("position",value.longValue());
        setResult(RESULT_OK,result);
        finish();
    }

    @Override protected void onDestroy() {
        ready=false;main.removeCallbacksAndMessages(null);
        if(video!=null)video.stopPlayback();
        super.onDestroy();
    }
}
