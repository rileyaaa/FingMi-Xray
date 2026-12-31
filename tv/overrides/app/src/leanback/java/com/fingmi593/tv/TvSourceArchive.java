package com.fingmi593.tv;

import com.fongmi.android.tv.bean.Config;
import com.github.catvod.utils.Path;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/** Only Config references produced by the ordinary TV picker. No directory listing. */
public final class TvSourceArchive {
    private static final String STORE = "tv-imported-sources";
    private static final String MARK = "/" + STORE + "/";
    // JSON and Base64 coexist in memory during the existing gzip save.
    private static final int MAX_BYTES = 8 * 1024 * 1024, MAX_FILES = 128;

    private TvSourceArchive() {}

    private static void require(boolean ok) {
        if (!ok || Thread.currentThread().isInterrupted()) throw new IllegalArgumentException("Invalid TV source archive");
    }

    private record Entry(String key, String digest, String name, File file) {}

    private static Map<String,Entry> references(File root, List<Config> rows, boolean relocate) throws IOException {
        Map<String,Entry> result = new LinkedHashMap<>();
        String prefix = "file://" + root.getAbsolutePath() + "/";
        for (Config row : rows) {
            String url = row.getUrl();
            if (!url.startsWith("file:///") || result.containsKey(url)) continue;
            int marker = url.indexOf(MARK);
            if (marker < 0) continue;
            // UrlUtil.toLocalUrl uses decoded, absolute paths. Never decode them twice.
            // A previous installation's prefix is metadata only, never a filesystem input.
            if (!url.startsWith(prefix) && !url.substring(0,marker).endsWith("/files")) continue;
            require(relocate || url.startsWith(prefix));
            String[] parts = url.substring(marker + MARK.length()).split("/", -1);
            require(parts.length == 3 && parts[0].matches("[a-f0-9]{32}") && parts[1].matches("[a-f0-9]{64}"));
            String name = parts[2];
            require(!name.isEmpty() && !name.equals(".") && !name.equals("..")
                    && name.indexOf('\\') < 0 && name.indexOf('\0') < 0);
            File file = new File(new File(new File(root, parts[0]), parts[1]), name);
            require(root.equals(root.getCanonicalFile()) && file.equals(file.getCanonicalFile()));
            for (File part = file; !part.equals(root); part = part.getParentFile()) {
                require(!java.nio.file.Files.isSymbolicLink(part.toPath()));
            }
            require(result.size() < MAX_FILES);
            result.put(url, new Entry(parts[0], parts[1], name, file));
        }
        return result;
    }

    public static JsonObject capture(List<Config> rows) {
        try {
            JsonObject data = new JsonObject(), files = new JsonObject();
            int left = MAX_BYTES;
            for (var ref : references(Path.files(STORE), rows, false).entrySet()) {
                Entry entry = ref.getValue();
                File file = entry.file();
                long length = file.length();
                require(file.isFile() && length > 0 && length <= left);
                byte[] bytes = new byte[(int) length];
                try (var input = new java.io.DataInputStream(new FileInputStream(file))) {
                    input.readFully(bytes);
                    require(input.read() == -1);
                }
                require(entry.digest().equals(TvImportedFile.digest(bytes)));
                files.addProperty(ref.getKey(), Base64.getEncoder().encodeToString(bytes));
                left -= bytes.length;
            }
            data.addProperty("version", 1);
            data.add("files", files);
            return data;
        } catch (IOException e) {
            throw new IllegalStateException("TV source unavailable", e);
        }
    }

    public static void restore(JsonElement data, List<Config> rows, Map<String,?> preferences,
                               Consumer<Map<String,?>> transaction) {
        List<TvImportedFile> batch = new ArrayList<>();
        try {
            File root = Path.files(STORE);
            var refs = references(root, rows, data != null);
            if (data == null) {
                // A legacy path-only backup is usable if its original file still exists.
                for (Entry entry : refs.values()) {
                    require(entry.file().isFile() && entry.digest().equals(TvImportedFile.digest(entry.file())));
                }
                transaction.accept(preferences);
                return;
            }
            require(data.isJsonObject());
            JsonObject manifest = data.getAsJsonObject();
            require(manifest.size() == 2 && manifest.has("version") && "1".equals(manifest.get("version").toString())
                    && manifest.has("files") && manifest.get("files").isJsonObject());
            JsonObject files = manifest.getAsJsonObject("files");
            require(files.keySet().equals(refs.keySet()));
            int left = MAX_BYTES;
            for (var ref : refs.entrySet()) {
                Entry entry = ref.getValue();
                JsonElement value = files.get(ref.getKey());
                require(value.isJsonPrimitive() && value.getAsJsonPrimitive().isString());
                String encoded = value.getAsString();
                require(encoded.length() <= 4 * ((left + 2) / 3));
                byte[] bytes = Base64.getDecoder().decode(encoded);
                require(bytes.length > 0 && bytes.length <= left);
                left -= bytes.length;
                TvImportedFile staged = TvImportedFile.stage(root, entry.key(), entry.name(), target -> {
                    try (FileOutputStream out = new FileOutputStream(target)) {
                        out.write(bytes);
                        out.getFD().sync();
                    }
                });
                batch.add(staged);
                // stage computes the digest from actual bytes and checks existing versions.
                require(staged.destination().equals(entry.file()));
            }
            Map<String,Object> next = new HashMap<>(preferences);
            for (Config row : rows) {
                String old = row.getUrl();
                Entry entry = refs.get(old);
                if (entry == null) continue;
                String local = "file://" + entry.file().getAbsolutePath();
                row.setUrl(local);
                next.replace("config_" + row.getType(), old, local);
            }
            require(!Thread.currentThread().isInterrupted());
            TvImportedFile.commit(batch, () -> transaction.accept(next));
        } catch (IOException e) {
            throw new IllegalStateException("TV source restore failed", e);
        } finally {
            for (TvImportedFile item : batch) item.close();
        }
    }
}
