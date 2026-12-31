package org.fingmi.tv598caller;

import android.app.Activity;
import android.content.Intent;
import android.content.ComponentName;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Permissionless test caller of the ordinary exported VIEW/result interface.
 * It never loads app classes, invokes private methods or supplies a return result.
 */
public final class ExternalCaller extends Activity {
    private TextView status;
    private boolean pending;
    private String outcome="READY";
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        Uri source=getIntent().getData();
        if(source==null||!"http".equals(source.getScheme())||!"127.0.0.1".equals(source.getHost())||source.getPort()<1||source.getPort()>65535||source.getQuery()!=null||source.getFragment()!=null||source.getUserInfo()!=null||!("/caller-one.mp4".equals(source.getPath())||"/caller-two.mp4".equals(source.getPath()))) {finish();return;}
        if(state!=null){pending=state.getBoolean("pending");outcome=state.getString("outcome","READY");}
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(30,30,30,30);
        status=new TextView(this);status.setTextSize(24);status.setText(outcome);root.addView(status);
        Button open=new Button(this);open.setText("Open authored clip");open.setAllCaps(false);open.setContentDescription("TV598 open authored clip");root.addView(open);setContentView(root);open.requestFocus();
        open.setOnClickListener(v->{
            if(pending)return;
            boolean one=source.getPath().equals("/caller-one.mp4");
            Intent request=new Intent(Intent.ACTION_VIEW,source).setType("video/mp4");
            request.setDataAndType(source,"video/mp4");request.setComponent(new ComponentName("com.fongmi.android.tv.tv598test","com.fongmi.android.tv.ui.activity.ExternalActivity"));
            request.putExtra("title",one?"Authored Caller One":"Authored Caller Two");request.putExtra("position",one?12000:24000);request.putExtra("return_result",true);
            pending=true;outcome="WAITING";status.setText(outcome);startActivityForResult(request,7);
        });
    }
    @Override protected void onSaveInstanceState(Bundle state){super.onSaveInstanceState(state);state.putBoolean("pending",pending);state.putString("outcome",outcome);}
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request!=7||!pending)return;
        pending=false;Object position=data==null||data.getExtras()==null?null:data.getExtras().get("position");
        String by=data==null?null:data.getStringExtra("end_by");
        outcome=result==RESULT_OK&&position instanceof Integer&&((Integer)position)>=0&&"user".equals(by)?"RETURNED "+position+" user":"RETURN_FAILED";
        status.setText(outcome);
    }
}
