package com.fongmi.android.tv.bean;

import android.text.TextUtils;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.api.parser.EpgParser;
import com.fongmi.android.tv.utils.Formatters;
import com.github.catvod.utils.Json;
import com.google.gson.JsonElement;
import com.google.gson.JsonSyntaxException;
import com.google.gson.TypeAdapter;
import com.google.gson.annotations.SerializedName;
import com.google.gson.reflect.TypeToken;
import com.google.gson.stream.JsonReader;
import com.google.gson.stream.JsonToken;
import com.google.gson.stream.JsonWriter;

import java.io.IOException;
import java.io.StringWriter;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;

public class Epg {

    @SerializedName("key")
    private String key;
    @SerializedName("date")
    private String date;
    @SerializedName("epg_data")
    private List<EpgData> list;

    private int width;

    public static Epg objectFrom(String str, String key, ZoneId zoneId) {
        return objectFrom(str, key, null, zoneId);
    }

    public static Epg objectFrom(String str, String key, String date, ZoneId zoneId) {
        if (!Json.isObj(str)) return EpgParser.getEpg(str, key, date, zoneId);
        try {
            Epg item;
            boolean recovered = false;
            try {
                item = App.gson().fromJson(str, Epg.class);
            } catch (JsonSyntaxException badRow) {
                item = recoverRows(str);
                recovered = true;
            }
            if (date != null && !item.equal(date)) return new Epg();
            // Only an explicit empty programme array can confirm an empty requested day.
            boolean emptyDay = item.list != null && item.list.isEmpty();
            item.setTime(zoneId);
            if (item.getList().isEmpty() && (recovered || (date != null && !emptyDay))) return new Epg();
            item.setKey(key);
            return item;
        } catch (Exception e) {
            return new Epg();
        }
    }

    private static Epg recoverRows(String str) {
        // Only replace the programme list reader, never the envelope's typed reader.
        var type = TypeToken.getParameterized(List.class, EpgData.class).getType();
        return App.gson().newBuilder().registerTypeAdapter(type, new ProgrammeReader()).create().fromJson(str, Epg.class);
    }

    private static final class ProgrammeReader extends TypeAdapter<List<EpgData>> {
        private boolean seen;

        @Override
        public List<EpgData> read(JsonReader in) throws IOException {
            if (seen || in.peek() != JsonToken.BEGIN_ARRAY) throw new JsonSyntaxException("Expected one programme list");
            seen = true;
            List<EpgData> valid = new ArrayList<>();
            in.beginArray();
            while (in.hasNext()) {
                if (in.peek() != JsonToken.BEGIN_OBJECT) {
                    in.skipValue();
                    continue;
                }
                String row = readRow(in);
                try {
                    valid.add(App.gson().fromJson(row, EpgData.class));
                } catch (JsonSyntaxException ignored) {
                    // The complete row was consumed. The next programme remains independent.
                }
            }
            in.endArray();
            return valid;
        }

        private String readRow(JsonReader in) throws IOException {
            // Preserve repeated names and the normal numeric reader, buffering only one row.
            TypeAdapter<JsonElement> value = App.gson().getAdapter(JsonElement.class);
            StringWriter buffer = new StringWriter();
            try (JsonWriter out = new JsonWriter(buffer)) {
                in.beginObject();
                out.beginObject();
                while (in.hasNext()) {
                    out.name(in.nextName());
                    value.write(out, value.read(in));
                }
                in.endObject();
                out.endObject();
            }
            return buffer.toString();
        }

        @Override
        public void write(JsonWriter out, List<EpgData> value) {
            throw new UnsupportedOperationException("Read only");
        }
    }

    public static Epg create(String key, String date) {
        Epg item = new Epg();
        item.setKey(key);
        item.setDate(date);
        item.setList(new ArrayList<>());
        return item;
    }

    public String getKey() {
        return TextUtils.isEmpty(key) ? "" : key;
    }

    public void setKey(String key) {
        this.key = key;
    }

    public String getDate() {
        return TextUtils.isEmpty(date) ? "" : date;
    }

    public void setDate(String date) {
        this.date = date;
    }

    public List<EpgData> getList() {
        return list == null ? Collections.emptyList() : list;
    }

    public void setList(List<EpgData> list) {
        this.list = list;
    }

    public int getWidth() {
        return width;
    }

    public void setWidth(int width) {
        this.width = width;
    }

    public boolean equal(String date) {
        return getDate().equals(date);
    }

    private void setTime(ZoneId zoneId) {
        // JSON may mix minute and second labels for one airing. Use the same
        // title and exact instants as XMLTV, retaining the first provider row.
        record Airing(String title, long start, long end) {}
        var seen = new HashSet<Airing>();
        var rows = new ArrayList<EpgData>();
        for (EpgData item : getList()) {
            if (item == null || !applyTime(item, zoneId)) continue;
            if (seen.add(new Airing(item.getTitle(), item.getStartTime(), item.getEndTime()))) rows.add(item);
        }
        setList(rows);
        // TV replay advances by index. Match XMLTV order and preserve ties from the provider.
        getList().sort(Comparator.comparingLong(EpgData::getStartTime));
    }

    private boolean applyTime(EpgData item, ZoneId zoneId) {
        Long start = parseEpgTime(getDate().concat(item.getStart()), zoneId);
        Long end = parseEpgTime(getDate().concat(item.getEnd()), zoneId);
        if (start == null || end == null) return false;
        item.setStartTime(start);
        item.setEndTime(end);
        if (item.getEndTime() < item.getStartTime()) item.checkDay(zoneId);
        // As in XMLTV, an empty interval cannot be the next catch-up request.
        if (item.getEndTime() <= item.getStartTime()) return false;
        item.trans();
        return true;
    }

    public EpgData getEpgData() {
        for (EpgData item : getList()) if (item.isSelected()) return item;
        return new EpgData();
    }

    public Epg selected() {
        long now = System.currentTimeMillis();
        for (EpgData item : getList()) item.setSelected(item.isInRange(now));
        return this;
    }

    public int getSelected() {
        for (int i = 0; i < getList().size(); i++) if (getList().get(i).isSelected()) return i;
        return -1;
    }

    public int getInRange() {
        long now = System.currentTimeMillis();
        for (int i = 0; i < getList().size(); i++) if (getList().get(i).isInRange(now)) return i;
        return -1;
    }

    private Long parseEpgTime(String source, ZoneId zoneId) {
        try {
            var fmt = source.length() > 16 ? Formatters.EPG_DT_LONG : Formatters.EPG_DT_SHORT;
            return LocalDateTime.parse(source, fmt).atZone(zoneId).toInstant().toEpochMilli();
        } catch (Exception ignored) {
            return null;
        }
    }
}
