package androidx.media3.mpvplayer;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Non-executable, bounded subset of the local TV button language. The entire file
 * is decoded into typed playback actions before the first one may run. No calls
 * to a Lua VM, libmpv's command parser, file resolvers, or a process launcher.
 */
final class TvButtonPlan {
    record Step(String mode, double amount, String target) {}

    private static final int MAX_ACTIONS = 64;
    final List<Step> press = new ArrayList<>();
    final Map<String, List<Step>> bindings = new LinkedHashMap<>();
    final List<Step> loaded = new ArrayList<>();
    private String input;
    private int offset, actions;

    TvButtonPlan(String text, boolean command, boolean startup) throws IOException {
        require(text != null && !text.isEmpty() && text.length() <= (command ? 1024 : 2 * 1024 * 1024));
        input = text;
        if (command) {
            require(!startup);
            press.add(decode(text));
        } else {
            if (take("local")) {
                need("mp"); need("="); need("require");
                boolean call = take("(");
                require(quoted().equals("mp"));
                if (call) need(")");
                take(";");
            }
            while (!done()) {
                need("mp"); need(".");
                if (startup && (take("add_key_binding") || take("add_forced_key_binding"))) {
                    need("("); need("nil"); need(",");
                    String key = quoted();
                    require(valid(key) && !bindings.containsKey(key));
                    need(",");
                    bindings.put(key, body());
                } else if (startup && take("register_event")) {
                    need("("); require(quoted().equals("file-loaded")); need(",");
                    loaded.addAll(body());
                } else {
                    press.add(statement());
                }
                take(";");
            }
        }
        require(actions != 0);
        input = null;
    }

    private List<Step> body() throws IOException {
        need("function"); need("("); need(")");
        var result = new ArrayList<Step>();
        while (!take("end")) {
            need("mp"); need(".");
            result.add(statement());
            take(";");
        }
        need(")");
        require(!result.isEmpty());
        return List.copyOf(result);
    }

    private Step statement() throws IOException {
        if (take("command")) {
            need("(");
            String words = quoted();
            need(")");
            return decode(words);
        }
        var words = new ArrayList<String>();
        if (take("commandv")) {
            need("(");
        } else {
            require(take("set_property") || take("set_property_bool") ||
                    take("set_property_native") || take("set_property_number"));
            need("(");
            words.add("set");
        }
        do {
            require(words.size() < 4);
            String word = literal();
            require(word.matches("[a-zA-Z0-9_./+-]{1,150}"));
            words.add(word);
        } while (take(","));
        need(")");
        return decode(String.join(" ", words));
    }

    static boolean valid(String s) { return s != null && s.matches("[A-Za-z0-9_-]{1,80}"); }

    private Step decode(String command) throws IOException {
        require(++actions <= MAX_ACTIONS && command.length() <= 1024 && command.matches("[a-zA-Z0-9_./+ -]+"));
        String[] word = command.trim().split(" +");
        if (word.length == 2 && word[0].equals("script-binding")) {
            String[] target = word[1].split("/", -1);
            require(target.length == 2 && valid(target[0]) && valid(target[1]));
            return new Step("binding", 0, word[1]);
        }
        if (word.length == 2 && word[0].equals("cycle") && word[1].equals("pause"))
            return new Step("toggle", 0, null);
        if (word.length == 3 && word[0].equals("set") && word[1].equals("pause")) {
            return switch (word[2]) {
                case "yes", "true" -> new Step("pause", 0, null);
                case "no", "false" -> new Step("play", 0, null);
                default -> throw invalid();
            };
        }
        if (word.length == 3 && word[1].equals("speed") && (word[0].equals("set") || word[0].equals("add"))) {
            double n = number(word[2]);
            boolean relative = word[0].equals("add");
            require(n >= (relative ? -5.0 : 0.1) && n <= 5.0);
            return new Step(relative ? "changeSpeed" : "speed", n, null);
        }
        if ((word.length == 2 || word.length == 3) && word[0].equals("seek")) {
            String basis = word.length == 2 ? "relative" : word[2];
            require(basis.matches("(absolute|relative)(\\+exact)?"));
            boolean relative = basis.startsWith("relative");
            double seconds = number(word[1]);
            require(seconds >= (relative ? -86400 : 0) && seconds <= 86400);
            return new Step(relative ? "delta" : "position", Math.round(seconds * 1000), null);
        }
        throw invalid();
    }

    private static double number(String s) throws IOException {
        require(s.matches("[-+]?(?:[0-9]{1,6}(?:\\.[0-9]{1,8})?|\\.[0-9]{1,8})"));
        return Double.parseDouble(s);
    }

    private boolean done() throws IOException {
        for (;;) {
            while (offset < input.length() && Character.isWhitespace(input.charAt(offset))) offset++;
            if (!input.startsWith("--", offset)) return offset == input.length();
            require(!input.startsWith("--[", offset));
            while (offset < input.length() && input.charAt(offset) != '\n' && input.charAt(offset) != '\r') offset++;
        }
    }

    private boolean take(String word) throws IOException {
        if (done() || !input.startsWith(word, offset)) return false;
        int end = offset + word.length();
        if (Character.isLetter(word.charAt(0)) && end < input.length()) {
            char next = input.charAt(end);
            if (Character.isLetterOrDigit(next) || next == '_') return false;
        }
        offset = end;
        return true;
    }

    private void need(String word) throws IOException { require(take(word)); }

    private String quoted() throws IOException {
        require(!done());
        char quote = input.charAt(offset++);
        require(quote == '\'' || quote == '"');
        int start = offset;
        while (offset < input.length() && input.charAt(offset) != quote) {
            char ch = input.charAt(offset++);
            require(ch != '\\' && !Character.isISOControl(ch) && offset - start <= 1024);
        }
        require(offset < input.length());
        return input.substring(start, offset++);
    }

    private String literal() throws IOException {
        require(!done());
        char c = input.charAt(offset);
        if (c == '\'' || c == '"') return quoted();
        if (take("true")) return "true";
        if (take("false")) return "false";
        int start = offset;
        while (offset < input.length() && "+-0123456789.".indexOf(input.charAt(offset)) >= 0) offset++;
        String s = input.substring(start, offset);
        number(s);
        return s;
    }

    private static IOException invalid() { return new IOException("Unsupported TV playback action"); }
    private static void require(boolean ok) throws IOException { if (!ok) throw invalid(); }
}
