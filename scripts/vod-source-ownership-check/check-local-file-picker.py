# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the TV and mobile local file pickers with their real entry points."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


STUBS = {
    "android/os/Bundle": "public class Bundle {}",
    "android/R": "public final class R { public static class id { public static final int home=1; } }",
    "android/view/MenuItem": "public record MenuItem(int getItemId) {}",
    "android/view/ViewGroup": "public class ViewGroup { public Object getContext(){return this;} }",
    "android/view/LayoutInflater": "public class LayoutInflater { public static LayoutInflater from(Object c){return new LayoutInflater();} }",
    "android/net/Uri": """public record Uri(java.io.File file) {
        public static Uri fromFile(java.io.File file){return new Uri(file);}
    }""",
    "android/content/Intent": """public class Intent {
        public android.net.Uri uri;
        public Intent setData(android.net.Uri uri){this.uri=uri;return this;}
    }""",
    "androidx/annotation/NonNull": "public @interface NonNull {}",
    "androidx/annotation/Nullable": "public @interface Nullable {}",
    "androidx/viewbinding/ViewBinding": "public interface ViewBinding {}",
    "androidx/appcompat/widget/Toolbar": "public class Toolbar { }",
    "androidx/recyclerview/widget/RecyclerView": """public class RecyclerView {
        public static final int NO_POSITION=-1;
        public abstract static class Adapter<T> {
            public abstract int getItemCount();
            public abstract T onCreateViewHolder(android.view.ViewGroup view,int type);
            public abstract void onBindViewHolder(T holder,int row);
            public void notifyDataSetChanged(){}
        }
        public static class ViewHolder {
            public int position;
            public ViewHolder(Object view){}
            public int getBindingAdapterPosition(){return position;}
        }
    }""",
    "com/fongmi/android/tv/R": """public class R {
        public static class drawable { public static final int ic_folder=1,ic_file=2; }
    }""",
    "com/fongmi/android/tv/databinding/ActivityFileBinding": """public class ActivityFileBinding implements androidx.viewbinding.ViewBinding {
        public static ActivityFileBinding last;
        public final Recycler recycler=new Recycler();
        public final Progress progressLayout=new Progress();
        public final androidx.appcompat.widget.Toolbar toolbar=new androidx.appcompat.widget.Toolbar();
        public final Label title=new Label();
        public static ActivityFileBinding inflate(android.view.LayoutInflater i){return last=new ActivityFileBinding();}
        public static class Label { public void setText(String s){} }
        public static class Progress { public int count=-1,updates; public void showContent(boolean empty,int n){count=n;updates++;} }
        public static class Recycler {
            public androidx.recyclerview.widget.RecyclerView.Adapter<?> adapter;
            public void setHasFixedSize(boolean v){} public void setVerticalSpacing(int n){}
            public void setSelectedPosition(int n){} public void scrollToPosition(int n){}
            public void setAdapter(androidx.recyclerview.widget.RecyclerView.Adapter<?> a){adapter=a;}
        }
    }""",
    "com/fongmi/android/tv/databinding/AdapterFileBinding": """public class AdapterFileBinding {
        public static AdapterFileBinding last;
        public static AdapterFileBinding inflate(android.view.LayoutInflater f,android.view.ViewGroup g,boolean b){return last=new AdapterFileBinding();}
        public final Widget name=new Widget(), image=new Widget(), root=new Widget();
        public Widget getRoot(){return root;}
        public static class Widget {
            public String shown;
            public java.util.function.Consumer<Widget> click;
            public void setText(String text){shown=text;}
            public void setImageResource(int image){}
            public void setOnClickListener(java.util.function.Consumer<Widget> action){click=action;}
            public void press(){click.accept(this);}
        }
    }""",
    "com/fongmi/android/tv/ui/base/BaseActivity": """public abstract class BaseActivity {
        public static final int RESULT_OK=-1;
        public boolean finished,destroyed;
        public int results,systemBack;
        public android.net.Uri result;
        public boolean isFinishing(){return finished;} public boolean isDestroyed(){return destroyed;}
        public void finish(){finished=true;}
        public void setResult(int code,android.content.Intent i){if(code!=RESULT_OK)throw new AssertionError();result=i.uri;results++;}
        public android.view.LayoutInflater getLayoutInflater(){return new android.view.LayoutInflater();}
        public void setSupportActionBar(androidx.appcompat.widget.Toolbar bar){}
        public ActionBar getSupportActionBar(){return new ActionBar();}
        public static class ActionBar { public void setDisplayHomeAsUpEnabled(boolean show){} }
        public void setTitle(String title){}
        public boolean onOptionsItemSelected(android.view.MenuItem item){return false;}
        protected abstract androidx.viewbinding.ViewBinding getBinding();
        protected abstract void initView(android.os.Bundle state);
        protected void onBackInvoked(){systemBack++;finish();}
    }""",
    "com/fongmi/android/tv/utils/PermissionUtil": """public class PermissionUtil {
        public static java.util.function.Consumer<Boolean> pending;
        public static void requestFile(Object activity,java.util.function.Consumer<Boolean> callback){pending=callback;}
        public static void answer(boolean grant){var cb=pending;pending=null;cb.accept(grant);}
    }""",
    "com/fongmi/android/tv/utils/ResUtil": "public class ResUtil { public static int dp2px(int n){return n;} }",
}

PROBE = """
package fixture;
import java.io.File;
import java.nio.file.Files;
import com.fongmi.android.tv.ui.activity.FileActivity;
import com.fongmi.android.tv.ui.adapter.FileAdapter;
import com.fongmi.android.tv.databinding.*;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.github.catvod.utils.Path;

public final class Picker {
    static int total, failed;
    static class Host extends FileActivity {
        ActivityFileBinding binding;
        Host(){binding=(ActivityFileBinding)getBinding();initView(new android.os.Bundle());}
        void back(){onBackInvoked();}
        FileAdapter adapter(){return (FileAdapter)binding.recycler.adapter;}
        void deliver(File file,boolean directory) throws Exception {
            try {
                FileActivity.class.getMethod("onItemClick",File.class,boolean.class).invoke(this,file,directory);
            } catch (NoSuchMethodException originalContract) {
                // Run the same assertions against a source tree before the render snapshot.
                FileActivity.class.getMethod("onItemClick",File.class).invoke(this,file);
            }
        }
    }
    record Card(FileAdapter.ViewHolder holder,AdapterFileBinding binding) {
        void tap(){binding.getRoot().press();}
    }
    static Card card(Host h,int row){
        var adapter=h.adapter();
        var holder=adapter.onCreateViewHolder(new android.view.ViewGroup(),0);
        holder.position=row;
        adapter.onBindViewHolder(holder,row);
        return new Card(holder,AdapterFileBinding.last);
    }
    static Card rootCard(Host h, java.nio.file.Path dir, java.nio.file.Path file){
        return card(h,Path.list(dir.toFile()).indexOf(file.toFile()));
    }
    static Host open(){var h=new Host();PermissionUtil.answer(true);return h;}
    static void test(String name,boolean ok){
        total++;
        if(!ok){failed++;System.out.println("FAIL "+name);}
    }
    public static void main(String[] args) throws Exception {
        var root=java.nio.file.Path.of(args[0]);Path.seed=root.toFile();
        var folder=Files.createDirectory(root.resolve("folder"));
        var other=Files.createDirectory(root.resolve("other"));
        var subtitle=Files.writeString(root.resolve("caption.srt"),"fixture");
        var inside=Files.writeString(folder.resolve("scene.srt"),"fixture");
        var doomed=Files.writeString(other.resolve("unplugged.srt"),"fixture");
        Host before=new Host();boolean backed=false;
        try {before.back();backed=before.finished&&before.systemBack==1;} catch(NullPointerException ignored){}
        test("Back works before storage permission returns",backed&&before.results==0);
        before.finish(); PermissionUtil.answer(true);
        test("late grant after picker closed cannot repaint",before.binding.progressLayout.updates==0);
        Host gone=new Host();gone.destroyed=true;PermissionUtil.answer(true);
        test("late grant after picker destroyed cannot repaint",gone.binding.progressLayout.updates==0);
        Host denied=new Host();PermissionUtil.answer(false);denied.back();
        test("permission denial leaves implicit Back cancellation",denied.finished&&denied.results==0);

        Host current=open();Card folderCard=card(current,0);folderCard.tap();
        test("visible folder still opens and shows its own item",current.adapter().getItemCount()==1&&!current.finished);
        card(current,0).tap();
        test("readable file still returns original caller result",current.finished&&current.results==1&&current.result.file().equals(inside.toFile()));
        Host normal=open();normal.deliver(folder.toFile(),true);normal.back();
        test("back from folder returns to root",!normal.finished&&normal.adapter().getItemCount()==3);
        normal.back();test("back at root cancels without selecting",normal.finished&&normal.results==0);
        Host stale=open();Card oldFile=card(stale,2);card(stale,0).tap();oldFile.tap();
        test("old row consumed after folder switch cannot return previous file",!stale.finished&&stale.results==0&&stale.adapter().getItemCount()==1);
        stale.deliver(subtitle.toFile(),false);
        test("activity also rejects a queued earlier-directory selection",!stale.finished&&stale.results==0);
        Host recycled=open();Card old=card(recycled,2);old.holder().position=-1;old.tap();
        test("invalid adapter position cannot complete selection",!recycled.finished&&recycled.results==0);

        Host unplugged=open();unplugged.deliver(other.toFile(),true);Card detached=card(unplugged,0);Files.delete(doomed);detached.tap();
        test("removed file never returns RESULT_OK; stale listing refreshed",!unplugged.finished&&unplugged.results==0&&unplugged.adapter().getItemCount()==0);
        Host vanished=open();Files.delete(other);vanished.deliver(other.toFile(),true);
        test("removed folder is not returned as a file",!vanished.finished&&vanished.results==0&&vanished.adapter().getItemCount()==2);
        Host finished=open();finished.finish();finished.deliver(subtitle.toFile(),false);
        test("queued click after closing cannot return a file",finished.results==0);
        var changed=Files.createDirectory(root.resolve("changed"));
        Host changedType=open();Card previousType=rootCard(changedType,root,changed);
        Files.delete(changed);Files.createFile(changed);
        previousType.tap();
        test("folder card cannot return a same-name replacement file",!changedType.finished&&changedType.results==0);
        if(!changedType.finished) rootCard(changedType,root,changed).tap();
        test("fresh regular file card returns a readable zero-byte file",changedType.results==1&&changedType.result.file().equals(changed.toFile()));
        Host changedAgain=open();Card previousFile=rootCard(changedAgain,root,changed);
        Files.delete(changed);Files.createDirectory(changed);
        previousFile.tap();
        test("file card cannot enter a same-name replacement folder",!changedAgain.finished
                &&changedAgain.results==0&&changedAgain.adapter().getItemCount()==Path.list(root.toFile()).size());
        Host duplicates=open();Card sameFile=rootCard(duplicates,root,subtitle);
        sameFile.tap();sameFile.tap();
        test("double file click cannot send a second result",duplicates.finished&&duplicates.results==1);
        Host m=open();if(args[1].equals("mobile")){
            test("toolbar Back is handled once",m.onOptionsItemSelected(new android.view.MenuItem(android.R.id.home))&&m.systemBack==1);
        }
        System.out.printf("LOCAL_FILE_PICKER %s %d/%d%n",args[1],total-failed,total);
        if(failed!=0)System.exit(1);
    }
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    base = args.root.resolve()
    path = (base / "catvod/src/main/java/com/github/catvod/utils/Path.java").read_text()
    methods = [re.search(rf"(?ms)^    [^\n]*\b{n}\(File\[\]? \w+\) \{{.*?^    \}}" if n == "sort"
                         else r"(?ms)^    public static List<File> list\(File dir\) \{.*?^    \}", path)[0]
               for n in ("sort", "list")]
    stubs = dict(STUBS)
    stubs["com/github/catvod/utils/Path"] = (
        "import java.io.File; import java.util.*; public class Path { "
        "public static File seed; public static File root(){return seed;} "
        + "\n".join(methods) + "}"
    )
    passed = True
    for flavor in ("leanback", "mobile"):
        with TemporaryDirectory(prefix="fingmi-local-picker-") as temp:
            work = Path(temp)
            root = work / "data"
            root.mkdir()
            ui = base / f"app/src/{flavor}/java/com/fongmi/android/tv/ui"
            files = [ui / "activity/FileActivity.java", ui / "adapter/FileAdapter.java"]
            for key, stub in stubs.items():
                target = work / (key + ".java")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("package " + key.rsplit("/", 1)[0].replace("/", ".") + "; " + stub)
                files.append(target)
            probe = work / "Picker.java"
            probe.write_text(PROBE)
            subprocess.run(["javac", "-encoding", "UTF-8", "-d", work, *files, probe], check=True)
            code = subprocess.run(["java", "-cp", work, "fixture.Picker", root, flavor]).returncode
            passed &= code == 0
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
