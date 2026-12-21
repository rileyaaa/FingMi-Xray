package org.fingmi593.wholeproof;
import android.app.UiAutomation;

/** Seed the last scale focus through normal controls, without changing aspect or capturing a picture. */
final class ExitSeed {
    static final String MODE="PV_MODE_EXIT_SEED";
    static final String SUCCEEDED="P05_EXIT_FOCUS_SEEDED_UNSCORED";
    static String run(ScaleActor.Device d){
        var value=ScaleActor.run(d,"Original",false,d.now()+6900);
        if(value.result()!=ScaleActor.Result.READY)return "P05_EXIT_SEED_"+value.result();
        return value.owner()!=null&&value.acknowledged()==0&&"Original".equals(value.from())&&
               "Original".equals(value.to())&&value.owner().equals(d.hidden())
               ?SUCCEEDED:"P05_EXIT_SEED_STILL_OWNED_UNWITNESSED";
    }
    static String android(UiAutomation ui){return run(ScaleActor.android(ui));}
}
