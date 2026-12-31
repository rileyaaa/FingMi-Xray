package com.fongmi.android.tv.bean;

import androidx.annotation.Nullable;

import com.fongmi.android.tv.api.parser.EpgParser;
import com.fongmi.android.tv.utils.Formatters;
import com.google.gson.Gson;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParseException;
import com.google.gson.JsonParser;
import com.google.gson.JsonSyntaxException;
import com.google.gson.TypeAdapter;
import com.google.gson.annotations.SerializedName;
import com.google.gson.reflect.TypeToken;
import com.google.gson.stream.JsonReader;
import com.google.gson.stream.JsonToken;
import com.google.gson.stream.JsonWriter;

import java.io.IOException;
import java.io.StringWriter;
import java.time.DateTimeException;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;

public class Epg {

    private static final Gson GSON = new Gson();

    @SerializedName("key")
    private String key;
    @SerializedName("date")
    private String date;
    @SerializedName("epg_data")
    private List<EpgData> list;

    private transient boolean xml;

    private static final long TV_EMPTY_GUIDE_TTL_MS = 60_000;
    private transient long nextConfirmedEmptyGuideFetch;

    public boolean hasUsableTvGuide(long now) {
        return !getList().isEmpty() || now < nextConfirmedEmptyGuideFetch;
    }

    public void markConfirmedEmptyTvGuide(long now) {
        if (getList().isEmpty()) nextConfirmedEmptyGuideFetch = now + TV_EMPTY_GUIDE_TTL_MS;
    }

    public static Epg objectFrom(String str, String key, ZoneId zoneId) {
        return objectFrom(str, key, null, zoneId);
    }

    public static Epg objectFrom(String str, String key, String date, ZoneId zoneId) {
        JsonObject json = parseJson(str);
        if (json == null) return EpgParser.getEpg(str, key, date, zoneId);
        return objectFrom(str, json, key, date, zoneId);
    }

    public static List<Epg> parseDays(String str, String key, ZoneId zoneId) {
        return parseDays(str, key, null, zoneId);
    }

    public static List<Epg> parseDays(String str, String key, String date, ZoneId zoneId) {
        JsonObject json = parseJson(str);
        if (json == null) return new ArrayList<>(EpgParser.getEpgDays(str, key, zoneId).values());
        Epg epg = objectFrom(str, json, key, date, zoneId);
        if (date != null) epg.setDisplayDates(zoneId);
        return List.of(epg);
    }

    private static Epg objectFrom(String str, JsonObject json, String key, String date, ZoneId zoneId) {
        try {
            Epg item;
            boolean recovered = false;
            try {
                item = GSON.fromJson(str, Epg.class);
            } catch (JsonSyntaxException badRow) {
                item = recoverRows(str);
                recovered = true;
            }
            if (item == null) return new Epg();
            if (item.getDate().isEmpty()) item.setDate(date);
            if (date != null && !item.equal(date)) return new Epg();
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
        return GSON.newBuilder().registerTypeAdapter(type, new ProgrammeReader()).create().fromJson(str, Epg.class);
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
                    valid.add(GSON.fromJson(row, EpgData.class));
                } catch (JsonSyntaxException ignored) {
                    // The complete row was consumed. The next programme remains independent.
                }
            }
            in.endArray();
            return valid;
        }

        private String readRow(JsonReader in) throws IOException {
            // Preserve repeated names and the normal numeric reader, buffering only one row.
            TypeAdapter<JsonElement> value = GSON.getAdapter(JsonElement.class);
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

    public static Epg createXml(String key, String date) {
        Epg item = create(key, date);
        item.xml = true;
        return item;
    }

    public boolean isXml() {
        return xml;
    }

    public String getKey() {
        return key == null ? "" : key;
    }

    public void setKey(String key) {
        this.key = key;
    }

    public String getDate() {
        return date == null ? "" : date;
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

    public boolean equal(String date) {
        return getDate().equals(date);
    }

    private void setDisplayDates(ZoneId zoneId) {
        for (EpgData item : getList()) {
            if (!item.isValidRange()) continue;
            if (item.getStart().length() < 16) item.setStart(Instant.ofEpochMilli(item.getStartTime()).atZone(zoneId).format(Formatters.EPG_FULL_SHORT));
            if (item.getEnd().length() < 16) item.setEnd(Instant.ofEpochMilli(item.getEndTime()).atZone(zoneId).format(Formatters.EPG_FULL_SHORT));
        }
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
        Long start = parseEpgTime(item.getStart(), zoneId);
        Long end = parseEpgTime(item.getEnd(), zoneId);
        if (start == null || end == null) return false;
        item.setStartTime(start);
        item.setEndTime(end);
        if (item.getEndTime() < item.getStartTime() && item.getEnd().length() < 16) {
            var onNextDay = Instant.ofEpochMilli(end).atZone(zoneId).toLocalDateTime().plusDays(1);
            if (zoneId.getRules().getValidOffsets(onNextDay).isEmpty()) return false;
            item.checkDay(zoneId);
        }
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
        return selected(System.currentTimeMillis());
    }

    Epg selected(long now) {
        boolean selected = false;
        for (EpgData item : getList()) {
            boolean current = !selected && item.isInRange(now);
            item.setSelected(current);
            selected |= current;
        }
        return this;
    }

    public int getSelected() {
        for (int i = 0; i < getList().size(); i++) if (getList().get(i).isSelected()) return i;
        return -1;
    }

    public int getInRange() {
        return getInRange(System.currentTimeMillis());
    }

    @Nullable
    public EpgData getCurrent() {
        int position = getInRange();
        return position < 0 ? null : getList().get(position);
    }

    int getInRange(long now) {
        for (int i = 0; i < getList().size(); i++) if (getList().get(i).isInRange(now)) return i;
        return -1;
    }

    private static JsonObject parseJson(String str) {
        if (str == null) return null;
        try {
            JsonElement element = JsonParser.parseString(str);
            return element.isJsonObject() ? element.getAsJsonObject() : null;
        } catch (JsonParseException e) {
            return null;
        }
    }

    private Long parseEpgTime(String time, ZoneId zoneId) {
        try {
            var local = parseDateTime(time);
            if (zoneId.getRules().getValidOffsets(local).isEmpty()) return null;
            return local.atZone(zoneId).toInstant().toEpochMilli();
        } catch (DateTimeException | ArithmeticException e) {
            return null;
        }
    }

    private LocalDateTime parseDateTime(String time) {
        if (time.length() == 16 || time.length() >= 19) return Formatters.parseEpgDateTime(time);
        String source = getDate().concat(time);
        return LocalDateTime.parse(source, source.length() > 16 ? Formatters.EPG_DT_LONG : Formatters.EPG_DT_SHORT);
    }
}
