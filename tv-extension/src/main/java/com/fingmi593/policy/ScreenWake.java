package com.fingmi593.policy;

/** One suspend/wake pair for the exact resumed owner, not every Android broadcast. */
public final class ScreenWake {
    public enum Change { NONE, SUSPENDED, WOKE }
    private int registration;
    private boolean armed, interactive;

    public void attach(int registration,boolean interactive) {
        this.registration=registration;
        this.interactive=interactive;
        this.armed=true;
    }

    public void detach() {
        armed=false;
        interactive=false;
    }

    public boolean active(int registration) { return armed && this.registration==registration; }
    public boolean isInteractive() { return armed && interactive; }

    public Change observe(int registration,boolean interactive) {
        if(!active(registration) || this.interactive==interactive) return Change.NONE;
        this.interactive=interactive;
        return interactive ? Change.WOKE : Change.SUSPENDED;
    }
}
