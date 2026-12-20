package org.fingmi593.l05proof;

import java.util.List;

/** Only synthetic semantic IDs may leave this instrument. */
final class L05Facts {
    static final String PKG="com.fongmi.android.tv";
    static final int CLICK=1, FOCUS=2, ON=4, SELECTED=8, ENABLED=16, LONG=32;
    record Node(String id,String text,int row,int window,int mask) {
        boolean has(int bits){return (mask&bits)==bits;}
    }
    record Frame(int window,List<Node> nodes) {
        Frame { nodes=List.copyOf(nodes); }
        boolean under(int child,int parent){
            if(child<0||parent<0||child>=nodes.size())return false;
            for(int n=child,lim=0;n>=0&&lim<=nodes.size();lim++){
                if(n==parent)return true;
                int next=nodes.get(n).row();
                if(next>=n)return false;
                n=next;
            }
            return false;
        }
    }
    record Observation(String state,String focus,String group,int groups,int rows,int selected) {
        String wire(){return String.join(",",state,focus,group,""+groups,""+rows,""+selected);}
    }
    private static final List<String> GROUP=List.of("K","N","S","B");
    private static final List<String> CH=List.of("T11","A12","T21","S22","T31","B32");
    private static final String[] IDS={"video","action","player","recycler","group","channel","epgData","control","bottom","digital","progressLayout","name","number","text","config","home","playPause","line","player","fingmiXray","decoder","seek","progress","center","pass","boot"};
    static String finiteId(String supplied) {
        String pre=PKG+":id/";
        if(supplied==null||!supplied.startsWith(pre))return "";
        String id=supplied.substring(pre.length());
        for(String s:IDS)if(s.equals(id))return s;
        return "";
    }
    static String label(String text){
        if(text==null)return "";
        return switch(text) {
            case "Keep","收藏" -> "K";
            case "Atlas North" -> "N";
            case "Atlas South" -> "S";
            case "Atlas Other" -> "B";
            case "Atlas Twin" -> "T";
            case "Atlas Anchor" -> "A";
            case "Atlas Spare" -> "S22";
            case "Atlas Beacon" -> "B32";
            case "Atlas Provider A" -> "PA";
            case "Atlas Provider B" -> "PB";
            case "11","12","21","22","31","32" -> text;
            default -> "?";
        };
    }
    private static int unique(Frame f,String id,int parent){
        int seen=-1;
        for(int n=0;n<f.nodes().size();n++)if(f.nodes().get(n).id().equals(id) && (parent<0||f.under(n,parent))){
            if(seen>=0)return -2;
            seen=n;
        }
        return seen;
    }
    private static int owner(Frame f,int label,int pane,int bits){
        for(int n=label,steps=0;n>pane&&steps<5;steps++,n=f.nodes().get(n).row()){
            if(f.under(n,pane)&&f.nodes().get(n).has(bits))return n;
        }
        return -1;
    }
    static Observation observe(Frame f){
        if(f==null||f.window()<0||f.nodes().isEmpty()||f.nodes().size()>240)return null;
        int focus=-1;
        for(int n=0;n<f.nodes().size();n++){
            var v=f.nodes().get(n);
            if(v.window()!=f.window()||v.row()>=n||v.row()<-1||(n==0)!=(v.row()==-1))return null;
            if(v.has(FOCUS)) {
                if(focus>=0||!v.has(ENABLED|ON))return null;
                focus=n;
            }
        }
        if(focus<0)return null;
        int video=unique(f,"video",-1);
        int track=unique(f,"track_video",-1);
        int drawer=unique(f,"recycler",-1), group=unique(f,"group",-1);
        int channel=unique(f,"channel",-1), epg=unique(f,"epgData",-1), rail=unique(f,"control",-1);
        int info=unique(f,"bottom",-1), digital=unique(f,"digital",-1), prog=unique(f,"progressLayout",-1);
        if(video==-2||track==-2||drawer==-2||group==-2||channel==-2||rail==-2||info==-2||digital!=-1||epg!=-1||prog!=-1)return null;
        if(track>=0){
            if(video<0||rail<0||!f.under(rail,video))return null;
            int strip=unique(f,"action",rail);
            if(strip<0||!f.under(track,strip)||!f.nodes().get(track).has(CLICK|ON|ENABLED))return null;
        }
        if(video<0){
            if(drawer<0||rail!=-1||group!=-1||channel!=-1||info!=-1||
                    unique(f,"boot",drawer)!=-1||unique(f,"pass",drawer)!=-1)return null;
            int mask=0;
            String focused=null;
            for(int i=0;i<f.nodes().size();i++){
                Node n=f.nodes().get(i);
                if(!n.id().equals("text")||!f.under(i,drawer))continue;
                int bit=switch(n.text()){case "PA"->1;case "PB"->2;default->0;};
                if(bit==0||(bit&mask)!=0||!n.has(CLICK|ON|ENABLED))return null;
                mask|=bit;
                if(focus==i)focused=n.text();
            }
            return mask==3&&focused!=null?new Observation("SOURCE",focused,"X",mask,0,0):null;
        }
        if(rail>=0){
            if(drawer>=0||group>=0||channel>=0||!f.under(focus,rail)||!f.nodes().get(focus).has(CLICK))return null;
            int a=unique(f,"config",rail), b=unique(f,"home",rail);
            if(a<0||b<0)return null;
            String at=focus==a?"CONFIG":focus==b?"HOME":"OTHER";
            return new Observation("RAIL",at,"X",0,0,0);
        }
        if(drawer<0){
            if(group>=0||channel>=0||focus!=video)return null;
            return new Observation(info>=0?"INFO":"FULL","VIDEO","X",0,0,0);
        }
        if(group<0||!f.under(group,drawer)||(channel>=0&&!f.under(channel,drawer)))return null;
        int gm=0,cm=0,sm=0;
        String g=null, hit=null;
        for(int i=0;i<f.nodes().size();i++){
            Node n=f.nodes().get(i);
            if(!n.id().equals("name"))continue;
            if(f.under(i,group)){
                int gi=GROUP.indexOf(n.text());
                int row=owner(f,i,group,CLICK|ON|ENABLED);
                if(gi<0||row<0||((1<<gi)&gm)!=0)return null;
                gm|=1<<gi;
                if(f.nodes().get(row).has(SELECTED)){
                    if(g!=null)return null;
                    g=n.text();
                }
                if(row==focus)hit="G"+n.text();
            }else if(channel>=0&&f.under(i,channel)){
                int row=owner(f,i,channel,CLICK|ON|ENABLED|LONG);
                int number=row<0?-1:unique(f,"number",row);
                if(number<0)return null;
                String text=n.text(),num=f.nodes().get(number).text();
                String key=switch(text){
                    case "T" -> "T"+num;
                    case "A" -> num.equals("12")?"A12":"";
                    case "S22" -> num.equals("22")?"S22":"";
                    case "B32" -> num.equals("32")?"B32":"";
                    default -> "";
                };
                int ci=CH.indexOf(key);
                if(ci<0||((1<<ci)&cm)!=0)return null;
                cm|=1<<ci;
                if(f.nodes().get(row).has(SELECTED))sm|=1<<ci;
                if(row==focus)hit=key;
            }
        }
        if(g==null||hit==null||Integer.bitCount(sm)>1||((gm&1)==0)||!matches(g,gm,cm,hit))return null;
        return new Observation("DRAWER",hit,g,gm,cm,sm);
    }
    private static boolean matches(String group,int gs,int rs,String focus) {
        if(focus.startsWith("G")&&!focus.equals("G"+group))return false;
        if(gs!=7&&gs!=9)return false; // Two authored groups or the alternate provider.
        return switch(group){
            case "N" -> gs==7&&rs==3;
            case "S" -> gs==7&&rs==12;
            case "B" -> gs==9&&rs==48;
            case "K" -> gs==7?(rs&~3)==0:(rs&~48)==0;
            default -> false;
        };
    }
}
