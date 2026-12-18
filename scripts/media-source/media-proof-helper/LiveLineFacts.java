package org.fingmi593.wholeproof;

/** Finite test observations; never print text, coordinates, or accessibility data. */
final class LiveLineFacts {
    enum State {
        WRONG_WINDOW, SURFACE_NOT_WITNESSED, PANEL_UNWITNESSED, CHIP_UNWITNESSED,
        TEXT_NOT_AVAILABLE, ALIAS_MISMATCH, CHIP_NOT_ENABLED, CHIP_ACTION_UNAVAILABLE,
        CHIP_OUTSIDE_CONTROL_BOUNDS, READY
    }
    static State classify(boolean owner,boolean player,boolean panel,boolean chip,
                          CharSequence label,String expected,boolean enabled,
                          boolean clickable,boolean action,boolean inside) {
        if(!owner)return State.WRONG_WINDOW;
        if(!player)return State.SURFACE_NOT_WITNESSED;
        if(!panel)return State.PANEL_UNWITNESSED;
        if(!chip)return State.CHIP_UNWITNESSED;
        if(label==null||label.length()==0)return State.TEXT_NOT_AVAILABLE;
        if(!expected.contentEquals(label))return State.ALIAS_MISMATCH;
        if(!enabled)return State.CHIP_NOT_ENABLED;
        if(!clickable||!action)return State.CHIP_ACTION_UNAVAILABLE;
        if(!inside)return State.CHIP_OUTSIDE_CONTROL_BOUNDS;
        return State.READY;
    }
    static final class Stable {
        private State previous,stable;
        private int window=-1;
        void read(State state,int current) {
            stable=(window==current&&current>=0&&previous==state)?state:null;
            previous=state;window=current;
        }
        String result() {
            return stable==null||stable==State.READY?"LIVE_LINE_SNAPSHOT_UNSTABLE":"LIVE_LINE_"+stable.name();
        }
    }
}
