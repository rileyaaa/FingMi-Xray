package androidx.media3.mpvplayer;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

public final class TvButtonsCheck {
    private static final String A = "0123456789abcdef".repeat(2);
    private static final String B = "fedcba9876543210".repeat(2);
    private static final String C = "abcde0123456789f".repeat(2);
    private static final String KEY = "tv-scripts/" + B, PRESS = "tv_" + B + "/run";
    private static int count;

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("TV buttons " + count);
        count++;
    }

    private static void invalid(String text, boolean command, boolean auto) {
        try {
            new TvButtons.Entry(A, "1", "player.lua", text, command, auto);
            throw new AssertionError("unexpectedly accepted " + text.substring(0, Math.min(text.length(), 35)));
        } catch (IOException expected) {
            count++;
        }
    }

    public static void main(String[] args) throws Exception {
        var log = new ArrayList<TvButtonPlan.Step>();
        var errors = new ArrayList<String>();
        boolean[] ready = {true};
        var owner = new TvButtons(step -> ready[0] && log.add(step));
        var isolated = new TvButtons(step -> { throw new AssertionError(); });
        owner.setLogListener(20, (label, level, message) -> errors.add(label));
        String startup = "local mp = require 'mp'\r\n-- local control only\n" +
                "mp.add_key_binding(nil, 'slow', function() mp.commandv('add','speed',-0.25) end)\n" +
                "mp.register_event('file-loaded', function() mp.set_property_number('speed',1.5) end)";
        var auto = new TvButtons.Entry(A, "8", "viewer.lua", startup, false, true);
        owner.setStartupScripts(List.of(auto), (item, ok) -> check(item == auto && ok));
        check(log.isEmpty());
        check(owner.getScriptData(auto.key).contains("\"state\":\"loaded\""));
        owner.fileLoaded();
        check(log.size() == 1 && log.get(0).amount() == 1.5 && log.get(0).mode().equals("speed"));
        check(owner.getInputBindings().equals("[{\"owner\":\"viewer\",\"cmd\":\"script-binding viewer/slow\"}]"));
        var button = new TvButtons.Entry(B, "9", "", "script-binding viewer/slow", true, false);
        owner.loadScript(button, (ok, client) -> check(ok && client == 1));
        check(!isolated.runScriptBinding(PRESS) && isolated.getScriptData(KEY) == null);
        check(!owner.runScriptBinding(PRESS + " ") && !owner.runScriptBinding("viewer/slow"));
        for (int i = 1; i <= 30; i++) {
            check(owner.runScriptBinding(PRESS));
            var receipt = owner.getScriptData(KEY);
            check(receipt.contains("\"state\":\"done\"") && receipt.contains("\"completed\":" + i + ","));
            check(log.get(i).mode().equals("changeSpeed") && log.get(i).amount() == -.25);
        }
        owner.unloadScript(1);
        check(!owner.runScriptBinding(PRESS) && owner.getScriptData(KEY) == null);
        var next = new TvButtons.Entry(B, "10", "skip.lua", "local mp=require('mp'); mp.command('seek 0.75 relative+exact');" +
                "mp.set_property_bool('pause', true); mp.commandv('seek','1.2','absolute'); mp.command('cycle pause')", false, false);
        owner.loadScript(next, (ok, id) -> check(ok && id == 2));
        owner.unloadScript(1);
        log.clear();
        check(owner.runScriptBinding(PRESS));
        check(log.size() == 4 && log.get(0).amount() == 750 && log.get(1).mode().equals("pause") &&
                log.get(2).amount() == 1200 && log.get(3).mode().equals("toggle"));
        check(owner.getScriptData(KEY).contains("\"generation\":\"10\""));
        ready[0] = false;
        owner.fileLoaded();
        check(errors.equals(List.of("viewer")) && owner.getInputBindings().equals("[]"));
        check(owner.runScriptBinding(PRESS) && owner.getScriptData(KEY).contains("\"state\":\"error\""));
        owner.unloadScript(2);
        ready[0] = true;
        var conflict = new TvButtons.Entry(C, "1", "viewer.lua", startup, false, true);
        owner.setStartupScripts(List.of(auto, conflict), (item, ok) -> check(!ok));
        check(owner.getInputBindings().equals("[]"));
        var cycle = new TvButtons.Entry(A, "4", "viewer.lua",
                "mp.add_key_binding(nil, 'slow', function() mp.command('script-binding viewer/slow') end)", false, true);
        owner.setStartupScripts(List.of(cycle), (item, ok) -> check(ok));
        owner.loadScript(button, (ok, id) -> check(ok));
        check(owner.runScriptBinding(PRESS) && owner.getScriptData(KEY).contains("\"state\":\"error\""));
        check(log.size() == 4);
        owner.clearStartup();
        check(owner.getInputBindings().equals("[]") && owner.getScriptData(auto.key) == null);
        owner.close();
        check(!owner.runScriptBinding(PRESS) && owner.getScriptData(KEY) == null);

        for (String command : new String[] {"run", "loadfile", "script-message", "script-opts", "load-script",
                "playlist-add", "set options", "get_property", "stop", "quit", "include", "sub-add",
                "set speed 6", "seek NaN", "seek 1; cycle pause", "seek 1\n", "script-binding x/y/z"}) {
            invalid(command, true, false);
            invalid("mp.command('" + command + "')", false, false);
        }
        for (String unsupported : new String[] {"os", "io", "package", "debug", "load", "require 'socket'",
                "mp.utils", "loadfile", "https://example.invalid/", "mp.command_native({})", "mp.commandv('seek',path)",
                "mp.command('cycle pause') trailing", "mp.command('cycle pause') --[[",
                "mp.command('cycle pause');".repeat(65), " ".repeat(2097153)}) {
            invalid(unsupported, false, true);
            invalid(unsupported, false, false);
        }
        check(log.size() == 4);
        System.out.println("OPEN_TV_BUTTONS " + count + " typed dispatch, generations, empty/invalid profiles and isolation");
    }
}
