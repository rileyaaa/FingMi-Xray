"""One read of the documented stock UiAutomator tree; no key injection."""
import re
import time
import xml.etree.ElementTree as ET

PHASES=frozenset(("HOME","SETTING","EDITOR","HISTORY","COLD_HOME"))
PKG="com.fongmi.android.tv"
# Keep V09's search/catalogue whitelist untouched. Only the two normal
# activities of the A05 Settings journey may authorize an A05 observation.
A05_WINDOW=re.compile(r"[ \t]*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 "
    r"com\.fongmi\.android\.tv/(?:com\.fongmi\.android\.tv)?\.ui\.activity\."
    r"(HomeActivity|SettingActivity)\}[ \t]*")
DUMP_CAP=15  # API30's documented 10s idle wait plus connect, render and serialization within the existing outer deadline.

def viewer(base,validate):
 class OwnedSnapshot(base):
  phase="HOME"
  def token(self):
   self.reserve(6)
   sh=self.tv["shell"]
   if type(self.pid) is not int or not 0<self.pid<100000000 or sh("pidof",PKG,timeout=2)!=str(self.pid):
    return None
   rows=[line for line in sh("dumpsys","window",timeout=4).splitlines()
        if line.lstrip().startswith("mCurrentFocus=")]
   hit=A05_WINDOW.fullmatch(rows[0]) if len(rows)==1 else None
   return (hit[2],hit[1].lower()) if hit else None
  def snap(self,activity):
   if self.phase not in PHASES or activity not in ("HomeActivity","SettingActivity"):
    raise ValueError("A05_SNAPSHOT_SCOPE")
   why=lambda label:"A05_"+self.phase+"_"+label
   guard=self.token()
   if guard is None or guard[0]!=activity:return None
   self.reserve(22)
   path="/data/local/tmp/fm593-a05-"+str(time.monotonic_ns())+".xml"
   # The UI can include content the user asked not to log. Never return shell
   # diagnostics. All explicit status codes are synthetic fixed vocabulary.
   cmd=(f"umask 077; f={path}; trap 'rm -f -- \"$f\"' EXIT; trap 'exit 1' HUP INT TERM; "+
      """out=$(uiautomator dump "$f" 2>&1); status=$?; case "$out" in
       *'ERROR: could not get idle state.'*) printf '%s\n' A05_ANDROID_IDLE; exit 0;;
       *'ERROR: null root node returned'*) printf '%s\n' A05_ANDROID_NO_ROOT; exit 0;;
       esac
       if [ "$status" -ne 0 ] || [ ! -s "$f" ]; then printf '%s\n' A05_TREE_MISSING; exit 0; fi
       cat -- "$f"
      """)
   try:r=self.tv["shell"]("sh","-c",cmd,timeout=DUMP_CAP,check=False)
   except self.tv.get("Stop",ValueError) as err:
    if str(err)=="ADB_SHELL_TIMEOUT":
     raise ValueError(why("HOST_UI_DUMP_TIMEOUT")) from None
    raise
   s=r.stdout.strip()
   result={"A05_ANDROID_IDLE":"ANDROID_NOT_IDLE","A05_ANDROID_NO_ROOT":"ANDROID_NULL_ROOT","A05_TREE_MISSING":"TREE_MISSING"}
   if s in result:raise ValueError(why(result[s]))
   if r.returncode!=0 or not 0<len(s)<=180000 or "<!" in s or not s.endswith("</hierarchy>"):
    raise ValueError(why("TREE_UNWITNESSED"))
   try:tree=ET.fromstring(s)
   except ET.ParseError:raise ValueError(why("TREE_UNWITNESSED")) from None
   nodes=tuple(tree.iter("node"))
   if tree.tag!="hierarchy" or not validate(nodes):raise ValueError(why("TREE_SCOPE"))
   if self.token()!=guard:raise ValueError(why("OWNER_CHANGED"))
   return guard[1],nodes
 return OwnedSnapshot
