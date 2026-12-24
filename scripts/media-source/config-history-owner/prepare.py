from pathlib import Path
import sys
phase=sys.argv[1];out=Path('fixture')
def body(s,sig):
 st=s.index(sig);i=s.index('{',st);depth=0
 while True:
  depth+=(s[i]=='{')-(s[i]=='}');i+=1
  if not depth:return s[st:i]
def methods(s,*m):return "\n".join(body(s,n) for n in m)
h=Path(phase+'/History.generated.java').read_text()
history='''package com.fongmi.android.tv.bean;
import com.fongmi.android.tv.db.AppDatabase;
public class History {
 public static void delete(int id){AppDatabase.get().watch.remove(id);AppDatabase.get().calls.add("history:"+id);}
'''
# Execute the real generated lock and store access code.
i=h.index('    private static final java.util.concurrent.locks.ReentrantReadWriteLock historyStore')
j=h.index('    public void clearOwnedStore()',i)
history+=h[i:j]+'\n}'
(out/'com/fongmi/android/tv/bean/History.java').write_text(history)
dialog=Path(phase+'/HistoryDialog.java').read_text()
(out/'Route.java').write_text('''
import android.app.Dialog;
import android.view.ViewGroup;
import androidx.fragment.app.FragmentActivity;
import com.fongmi.android.tv.impl.ConfigListener;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.ui.adapter.ConfigAdapter;
import com.fongmi.android.tv.databinding.AdapterConfigBinding;
public class Route implements ConfigAdapter.OnClickListener {
 final Dialog window=new Dialog();
 static class Host extends FragmentActivity implements ConfigListener {
     int selected; Config last;
     @Override public void setConfig(Config item){selected++;last=item;}
 }
 final Host host=new Host();
 final int type; final boolean readOnly;
 final ConfigAdapter adapter; int dismissed; boolean added=true,stateSaved;
 Route(int type, boolean readOnly){this.type=type;this.readOnly=readOnly;adapter=new ConfigAdapter(this).readOnly(readOnly).addAll(type);}
 boolean isAdded(){return added;} boolean isStateSaved(){return stateSaved;}
 Dialog getDialog(){return window;}
 FragmentActivity getActivity(){return host;}
 void dismiss(){dismissed++;window.showing=false;}
 ConfigAdapter.ViewHolder holder(int i){var holder=adapter.onCreateViewHolder(new ViewGroup(),0);bind(holder,i);return holder;}
 void bind(ConfigAdapter.ViewHolder holder,int i){holder.pos=i;adapter.onBindViewHolder(holder,i);}
 AdapterConfigBinding row(int i){return binding(holder(i));}
 AdapterConfigBinding binding(ConfigAdapter.ViewHolder holder){
 try{var f=holder.getClass().getDeclaredField("binding");f.setAccessible(true);return (AdapterConfigBinding)f.get(holder);}
 catch(Exception e){throw new AssertionError(e);}
 }
'''+methods(dialog,"private FragmentActivity activeHost()","private boolean ownsItem(Config item)","public void onTextClick(Config item)","public void onDeleteClick(Config item)")+"\n}")
