"""Execute pinned Android11 FocusFinder, Material margins and stock TV tab focus methods."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import runpy
import subprocess as sp
import sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
REF=Path(sys.argv[1]).resolve(strict=True)
OLD=Path(sys.argv[2]).resolve(strict=True)
PINS={
"Material":"1429c414e6e1224d80a11a10b1c73dc52785adbba987ee5452039722a5350eae",
"Framework":"4110c71de9a367eb365ca6f3afb40616bc893b377cac53233ec267274c6e310a",
"Tabs":"e15bf92b704a1841e027eef1c112a45c6558c60a162fca51a439270b08f75533",
"Panel":"a2acec55290c4b05451dd7ade2f0c9f3ab71d785a8d7930ea161daa4aba02773",
"Dialog":"90c46041961ae4c226dcb6588db5113f56c58a4d86babc304c2c68fb47009d34",
"Style":"0862b888de0be71a98adc43dd2d1af42afa41d9188cdd669529d1bdb87f48ca0",
"Version":"300099ce7efdc5ca8ddb23c47a5decbc6852faabadc8bab53a591f05dd0f1c67",
}
sources={}
for n,h in PINS.items():
    f=REF/(n+".excerpt")
    data=f.read_bytes()
    assert not f.is_symlink() and hashlib.sha256(data).hexdigest()==h,n
    sources[n]=data.decode()
assert "material = \"1.14.0\"" in sources["Version"]
assert 'name="strokeWidth">1.5dp' in sources["Style"]
assert "Util.isLeanback()) new SideSheet()" in sources["Dialog"]
assert "button.setNextFocusDownId(tab.getId())" in sources["Panel"]
assert "PlaybackDialogFocus.selectFirstTab(binding.getRoot(), binding.tabGroup, binding.tabAppearance)" in sources["Panel"]
layout=REPO/"app/src/leanback/res/layout/dialog_subtitle_setting.xml"
android="{http://schemas.android.com/apk/res/android}"
xml=ET.parse(layout)
group=next(el for el in xml.iter() if el.get(android+"id")=="@+id/tabGroup")
assert group.tag=="com.google.android.material.button.MaterialButtonToggleGroup"
role=("tabAppearance","tabAdjust","tabOffset","tabAdvanced")
assert tuple(el.get(android+"id") for el in group)==tuple("@+id/"+n for n in role)
assert all(el.get("style")=="@style/PlaybackDialogTab" for el in group)
assert len([el for el in xml.iter() if el.get(android+"id")=="@+id/offset"])==1

J=r"""
import static java.lang.Math.min;
import java.util.*;
import java.util.function.*;
final class StockTabs {
  static class View {
    static final int FOCUS_LEFT=17,FOCUS_RIGHT=66,FOCUS_UP=33,FOCUS_DOWN=130;
    final int id,stroke;
    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams();
    BiConsumer<View,Boolean> onFocus;
    View(int id,int stroke){this.id=id;this.stroke=stroke;}
    int getId(){return id;}
    void setOnFocusChangeListener(BiConsumer<View,Boolean> listener){onFocus=listener;}
    void setLayoutParams(LinearLayout.LayoutParams next){lp=next;}
  }
  static final class LinearLayout {
    static final class LayoutParams {
      int leftMargin,rightMargin,topMargin,bottomMargin,start,end;
      void setMarginEnd(int n){end=n;}
      void setMarginStart(int n){start=n;}
    }
  }
  static final class MaterialButton extends View {
    MaterialButton(int id,int stroke){super(id,stroke);}
    int getStrokeWidth(){return stroke;}
    void setShouldDrawSurfaceColorStroke(boolean b){}
  }
  interface Listen {void item(MaterialButtonToggleGroup group,int id,boolean checked);}
  static final class MaterialButtonToggleGroup {
    Listen listener;
    int checked=-1;
    void addOnButtonCheckedListener(Listen l){listener=l;}
    void check(int id){if(id!=checked){checked=id;listener.item(this,id,true);}}
  }
  static final class Util {static boolean isLeanback(){return true;}}
  static final class Rect {
    final int left,top,right,bottom;
    Rect(int l,int t,int r,int b){left=l;top=t;right=r;bottom=b;}
    int height(){return bottom-top;}
    int width(){return right-left;}
  }
  final int HORIZONTAL=0,VERTICAL=1,spacing;
  final MaterialButton[] list;
  StockTabs(int n,int stroke,int spacing){
    this.spacing=spacing;list=new MaterialButton[n];
    for(int i=0;i<n;i++)list[i]=new MaterialButton(i,stroke);
  }
  int getFirstVisibleChildIndex(){return 0;}
  int getChildCount(){return list.length;}
  int getOrientation(){return HORIZONTAL;}
  View getChildAt(int n){return list[n];}
  MaterialButton getChildButton(int n){return list[n];}
  LinearLayout.LayoutParams buildLayoutParams(View v){return v.lp;}
  [MATERIAL]
  [FRAMEWORK]
  [PRODUCT]
  int best(Rect[] rows,int from,int dir){
    Rect source=rows[from],best=source;
    int found=-1;
    for(int i=0;i<rows.length;i++)if(i!=from&&isBetterCandidate(dir,source,rows[i],best)){
      found=i;best=rows[i];
    }
    return found;
  }
  void report(int width){
    adjustChildMarginsAndUpdateLayout();
    Rect[] bounds=new Rect[list.length];
    int left=813;
    for(int i=0;i<list.length;i++){
      left+=list[i].lp.start;
      bounds[i]=new Rect(left,61,left+width,116);left+=width;
    }
    var group=new MaterialButtonToggleGroup();
    var onTab=new ArrayList<Integer>();
    bindTabs(group,list,onTab::add);
    group.check(0);
    for(int i=0;i<list.length-1;i++){
      int next=best(bounds,i,View.FOCUS_RIGHT);
      if(next!=i+1||best(bounds,next,View.FOCUS_LEFT)!=i)throw new AssertionError("native focus");
      list[next].onFocus.accept(list[next],true);
      if(onTab.get(onTab.size()-1)!=next||group.checked!=next)throw new AssertionError("stock focus tabs");
    }
    for(Rect r:bounds)System.out.println(r.left+" "+r.top+" "+r.right+" "+r.bottom);
  }
  public static void main(String[] args){
    new StockTabs(Integer.parseInt(args[0]),Integer.parseInt(args[1]),Integer.parseInt(args[2])).report(98);
  }
}
""".replace("[MATERIAL]",sources["Material"]).replace("[FRAMEWORK]",sources["Framework"]).replace("[PRODUCT]",sources["Tabs"])
R=runpy.run_path(str(HERE/"offset-remote.py"))
B=runpy.run_path(str(OLD))
cases=0
with TemporaryDirectory(prefix="p08-stock-focus-") as folder:
    td=Path(folder);f=td/"StockTabs.java";f.write_text(J)
    sp.run(("java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
            "-Xlint:all,-options","-Werror","-d",folder,str(f)),check=True,timeout=30)
    for n in (3,4):
        for stroke,spacing in ((1,0),(2,0),(3,0),(6,0),(2,5)):
            parsed=sp.check_output(("java","-cp",folder,"StockTabs",str(n),str(stroke),str(spacing)),timeout=8).decode().splitlines()
            boxes=tuple(tuple(map(int,line.split())) for line in parsed)
            options=tuple(zip(role,boxes))
            state=R["Shape"]("c01","SETTINGS","tabAppearance",options)
            old=B["Shape"]("c01","SETTINGS","tabAppearance",options)
            assert R["route"](state,"tabOffset")==("DPAD_RIGHT","tabAdjust")
            # In the overlap, the old sorted gap logic skips the adjacent
            # real FocusFinder winner, despite sending the same plain key.
            assert B["route"](old,"tabOffset")==("DPAD_RIGHT","tabOffset" if spacing==0 else "tabAdjust")
            state=R["Shape"]("c01","SETTINGS","tabAdjust",options)
            assert R["route"](state,"tabOffset")==("DPAD_RIGHT","tabOffset")
            if n==4:
                state=R["Shape"]("c01","SETTINGS","tabAdvanced",options)
                assert R["route"](state,"tabOffset")==("DPAD_LEFT","tabOffset")
            cases+=1
    for geom in (((810,60,940,112),(825,60,1080,112),(1060,60,1200,112)),
                 ((810,60,940,112),(938,62,1070,111),(1072,60,1200,112)),
                 ((870,60,1000,112),(810,60,940,112),(1000,60,1200,112))):
        assert not R["route"](R["Shape"]("c01","SETTINGS","tabAppearance",tuple(zip(role,geom))),"tabOffset")
print(f"P08_FRAMEWORK_MATERIAL_PRODUCT {cases}/{cases}; actual JVM published methods with UI doubles; 8 old overlap detours reproduced; 3 ambiguous geometries refused")
