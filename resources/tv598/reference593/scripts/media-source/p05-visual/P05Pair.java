package org.fingmi593.wholeproof;

import java.util.function.LongSupplier;

/** Two real composed phases, with no image or window identity in the response. */
final class P05Pair {
    static final String MODE="P05_OWNED_FRAME_PAIR";
    static final String PREFIX="P05_PAIR_PRIVATE;";
    static final String OWNER="P05_PAIR_OWNER_UNWITNESSED";
    static final String CLOCK="P05_PAIR_CAPTURE_CLOCK_UNWITNESSED";
    static final String CAPTURE="P05_PAIR_CAPTURE_UNAVAILABLE";
    static final String EARLY="P05_PAIR_EARLY_UNWITNESSED";
    static final String BEFORE_FIRST="P05_PAIR_LATE_PATTERN_BEFORE_FIRST";
    static final String DARK="P05_PAIR_PRE_FIRST_DARK_GRID_SAMPLES";
    static final String OTHER="P05_PAIR_PRE_FIRST_OTHER_GRID_SAMPLES";
    static final String MIXED="P05_PAIR_PRE_FIRST_MIXED_GRID_SAMPLES";
    static final String RAW_DARK="P05_FRAME_FIXED_GRID_DARK";
    static final String RAW_OTHER="P05_FRAME_FIXED_GRID_OTHER";
    static final String LATE="P05_PAIR_LATE_UNWITNESSED";
    static final String LATE_STABILITY="P05_PAIR_LATE_STABILITY_UNWITNESSED";
    static final long LIMIT=25_000L, MAX_SHUTTER=1200L, LATE_DWELL=2800L;
    private P05Pair() {}
    record Frame(String type,long start,long end) {}
    interface View {
        Object owner();
        Frame capture(Object exact);
        void pause(long millis) throws InterruptedException;
    }

    static String run(View view,LongSupplier time) throws InterruptedException {
        long opened=time.getAsLong();
        if(opened<=0 || opened>Long.MAX_VALUE-LIMIT) return CLOCK;
        long finish=opened+LIMIT;
        Object owner=view.owner();
        if(owner==null) return OWNER;
        Frame early=null, lateSeed=null;
        boolean usable=false, sawLate=false;
        int dark=0,other=0;
        long prior=opened;
        for(int attempt=0; attempt<43; attempt++){
            long t=time.getAsLong();
            if(t<prior)return CLOCK;
            if(t>=finish)break;
            if(!owner.equals(view.owner()))return OWNER;
            Frame candidate=view.capture(owner);
            if(!owner.equals(view.owner()))return OWNER;
            long observed=time.getAsLong();
            if(observed<t)return CLOCK;
            if(observed>=finish)break;
            if(candidate!=null){
                if(OWNER.equals(candidate.type()))return OWNER;
                if(candidate.start()<t || candidate.end()>observed || candidate.end()<candidate.start() ||
                   candidate.end()-candidate.start()>MAX_SHUTTER)return CLOCK;
                if(!CAPTURE.equals(candidate.type()))usable=true;
                if(early==null){
                    if(RAW_DARK.equals(candidate.type()))dark++;
                    if(RAW_OTHER.equals(candidate.type()))other++;
                }
                if (FrameGrid.FIRST.equals(candidate.type())) {
                    if (sawLate) return LATE_STABILITY;
                    if (early == null) early = candidate;
                } else if (FrameGrid.SECOND.equals(candidate.type())) {
                    if (early == null) return BEFORE_FIRST;
                    if (candidate.start() <= early.end() || candidate.end() - early.start() > LIMIT) return CLOCK;
                    sawLate = true;
                    if (lateSeed == null) lateSeed = candidate;
                    // The colour switches before the independent late-position
                    // interval. Keep observing the exact pattern in the same
                    // window, then sample inside the authored phase.
                    if (candidate.start() - lateSeed.end() >= LATE_DWELL)
                        return PREFIX + early.start() + "," + early.end() + "," + candidate.start() + "," + candidate.end();
                } else {
                    lateSeed = null; // A gap cannot count toward stable dwell.
                }
            } else {
                lateSeed = null;
            }
            prior=observed;
            view.pause(Math.min(625L,Math.max(0,finish-observed)));
        }
        if(!usable)return CAPTURE;
        if(early!=null)return sawLate?LATE_STABILITY:LATE;
        if(dark>=2 && other==0)return DARK;
        if(other>=2 && dark==0)return OTHER;
        if(dark>0 && other>0)return MIXED;
        return EARLY;
    }
}
