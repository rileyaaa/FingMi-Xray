    // Optical/UI geometry and input focus are separate from media state.
    // This read-only probe never initiates a key, click or instrumentation cascade.
    private record Compact(Owner at,AccessibilityNodeInfo frame,AccessibilityNodeInfo title,
                           AccessibilityNodeInfo player,Rect area,Rect video,Rect name) {}
    private record CompactResult(Compact panel,String reason) {}
    private static CompactResult compactNo(String detail){return new CompactResult(null,detail);}
    private static final Set<String> COMPACT_BARRIERS=Set.of("control","action","seek_preview",
                                                            "error","center","loading","progress");
    private static CompactResult readCompact(UiAutomation ui) {
        var at=owner(ui);
        if(at.fault()!=null)return compactNo("OWNER_"+at.fault().name());
        var root=at.root();int id=at.id();
        var scope=dialogRole(root,"progressLayout",id);
        var frame=dialogRole(root,"video",id);
        var title=dialogRole(root,"name",id);
        var player=dialogRole(root,"player",id);
        if(scope.duplicate()||frame.duplicate()||title.duplicate()||player.duplicate())
            return compactNo("ROLE_AMBIGUOUS");
        var a=scope.node();var v=frame.node();var t=title.node();var p=player.node();
        if(a==null||v==null||t==null||p==null||!a.equals(v.getParent())||
                !a.equals(t.getParent())||depthToRoot(p,v,id)<=0)return compactNo("ROLE_MISSING");
        if(t.getText()==null||!"Atlas593".contentEquals(t.getText()))return compactNo("TITLE");
        var box=box(a);var vb=box(v);var tb=box(t);var pb=box(p);
        if(!at.bounds().contains(box)||!box.contains(vb)||!box.contains(tb)||!vb.contains(pb)||
            box.width()<320||box.height()<180||tb.left<vb.right||tb.top<vb.top||tb.top>=vb.bottom||
            (vb.width()*100>=box.width()*96&&vb.height()*100>=box.height()*96))
            return compactNo("GEOMETRY");
        for(var k:COMPACT_BARRIERS) {
            var barrier=dialogRole(root,k,id);
            if(barrier.duplicate()||barrier.node()!=null)return compactNo("OBSCURED");
        }
        var f=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(f==null)return compactNo("NO_INPUT_FOCUS");
        if(!own(f,id)||!v.equals(f)||!v.isFocused()||!v.isEnabled()||!v.isClickable()||!v.isFocusable())
            return compactNo("FOCUS_DIFFERENT");
        var last=owner(ui);
        if(last.fault()!=null||!at.equals(last))return compactNo("OWNER_CHANGED");
        return new CompactResult(new Compact(at,v,t,p,box,vb,tb),"FOCUSED");
    }
    static String compactReadOnly(UiAutomation ui){
        final String prefix="P06_COMPACT_READ_";
        var start=SystemClock.elapsedRealtime();
        var a=readCompact(ui);
        if(SystemClock.elapsedRealtime()-start>=1500)return prefix+"DEADLINE";
        if(a.panel()==null)return prefix+a.reason();
        SystemClock.sleep(140);
        if(SystemClock.elapsedRealtime()-start>=1500)return prefix+"DEADLINE";
        var b=readCompact(ui);
        if(SystemClock.elapsedRealtime()-start>=1500)return prefix+"DEADLINE";
        return prefix+(a.equals(b)?"FOCUSED":"CHANGED");
    }
