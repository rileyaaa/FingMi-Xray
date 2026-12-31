import com.sun.jdi.*;
import com.sun.jdi.connect.AttachingConnector;
import java.util.*;

/** Read-only, no method invocation. Only this disposable synthetic test player. */
public final class MpvCaptionDebug {
 static Value get(ObjectReference o,String name){
  if(o==null)return null;
  var fields=o.referenceType().allFields().stream().filter(f->f.name().equals(name)).toList();
  return fields.size()==1?o.getValue(fields.get(0)):null;
 }
 static ObjectReference object(Value v){return v instanceof ObjectReference o?o:null;}
 static String bool(Value v){return v instanceof BooleanValue b?(b.value()?"1":"0"):"UNKNOWN";}
 static void put(String key,String value){System.out.println(key+"="+value);}
 static String string(Value v){return v instanceof StringReference s?s.value():"";}
 static void style(String prefix,ObjectReference o){
  put(prefix+"_PRESENT",o==null?"0":"1");if(o==null)return;
  Value v=get(o,"values");if(!(v instanceof ArrayReference a)||a.length()!=16){put(prefix+"_SHAPE","INVALID");return;}
  for(int i:new int[]{0,1,2,3,9,10,14,15}){
   String s=string(a.getValue(i));put(prefix+"_SLOT_"+i,s.matches("[+-]?[0-9]{1,6}(\\.[0-9]{1,16})?")?s:"UNEXPECTED");
  }
  for(int i:new int[]{6,7,8}){String s=string(a.getValue(i));put(prefix+"_SLOT_"+i,s.matches("#[0-9A-Fa-f]{8}")?s:"UNEXPECTED");}
  for(int i:new int[]{4,5,11}){String v2=string(a.getValue(i));put(prefix+"_SLOT_"+i,Set.of("no","yes","scale","force","strip","background-box","outline-and-shadow").contains(v2)?v2:"OTHER");}
  String family=string(a.getValue(12)),dir=string(a.getValue(13));
  put(prefix+"_FAMILY_NONEMPTY",family.isEmpty()?"0":"1");
  put(prefix+"_DIR_KIND",dir.isEmpty()?"EMPTY":Set.of("/system/fonts","/product/fonts","/system_ext/fonts","/vendor/fonts").contains(dir)?"SYSTEM":"OTHER");
 }
 public static void main(String[] args)throws Exception {
  AttachingConnector c=Bootstrap.virtualMachineManager().attachingConnectors().stream().filter(x->x.name().equals("com.sun.jdi.SocketAttach")).findFirst().orElseThrow();
  var p=c.defaultArguments();p.get("hostname").setValue("127.0.0.1");p.get("port").setValue(args[0]);p.get("timeout").setValue("6000");VirtualMachine vm=c.attach(p);
  boolean suspended=false;
  try {
   vm.suspend();suspended=true;
   put("INSTANCE_INFO",vm.canGetInstanceInfo()?"1":"0");
   for(String name:List.of("androidx.media3.mpvplayer.MpvPlayer","com.fingmi593.tv.MpvPlaybackWorker")){
    var types=vm.classesByName(name);String prefix=name.endsWith("Worker")?"WORKER":"PLAYER";
    if(types.size()!=1){put(prefix+"_TYPES",Integer.toString(types.size()));continue;}
    var objects=types.get(0).instances(8);put(prefix+"_COUNT",Integer.toString(objects.size()));int n=0;
    for(var o:objects){String k=prefix+"_"+(n++);
     if(prefix.equals("PLAYER")){
      put(k+"_INITIALIZED",bool(get(o,"initialized")));put(k+"_PRIMARY_VISIBLE",bool(get(o,"primaryVisible")));put(k+"_SECONDARY_VISIBLE",bool(get(o,"secondaryVisible")));style(k+"_REQUESTED",object(get(o,"style")));
     }else{
      put(k+"_SAMPLE_TEXT",bool(get(o,"sampleText")));var text=object(get(o,"text"));var primary=object(get(text,"primary"));put(k+"_NATIVE_LINE_PRESENT",primary==null?"0":"1");put(k+"_NATIVE_AUTHORED_CUE",string(get(primary,"text")).contains("TV598 synthetic subtitle")?"1":"0");
      var state=object(get(o,"state"));var clock=object(get(state,"clock"));put(k+"_CLOCK_SEEKABLE",bool(get(clock,"seekable")));
      put(k+"_RETIRING",bool(get(o,"retiring")));style(k+"_APPLIED",object(get(o,"appliedCaptions")));
      var pending=object(get(o,"pending"));style(k+"_PENDING",object(get(pending,"captions")));
      for(String label:List.of("requestedVisibility","appliedVisibility")){
       var vis=object(get(o,label));put(k+"_"+label+"_MAIN",bool(get(vis,"main")));put(k+"_"+label+"_SECOND",bool(get(vis,"second")));
      }
     }
    }
   }
   put("DEBUG_READ_DONE","1");
  }finally{if(suspended)vm.resume();vm.dispose();}
 }
}
