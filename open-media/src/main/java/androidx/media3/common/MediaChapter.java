package androidx.media3.common;

/** Public-source TV chapter entry. A selection is valid for its originating playback item only. */
public final class MediaChapter {
    /** Direct native players own the chapter token and arbitrate seeks on their worker. */
    public interface Provider {
        java.util.List<MediaChapter> getCurrentMediaChapters();
        boolean selectChapter(MediaChapter chapter);
    }

    public final int index;
    public final String label;
    public final long timeUs;
    public final boolean selected;
    private final Object owner;

    public MediaChapter(Object owner, int index, String label, long timeUs, boolean selected) {
        this.owner = java.util.Objects.requireNonNull(owner);
        if (index < 0 || timeUs < 0) throw new IllegalArgumentException("Invalid chapter");
        this.index = index;
        this.timeUs = timeUs;
        this.label = label == null || label.trim().isEmpty() ? Integer.toString(index + 1) : label;
        this.selected = selected;
    }

    public MediaChapter withSelection(boolean value) {
        return value == selected ? this : new MediaChapter(owner, index, label, timeUs, value);
    }

    public boolean sameEntry(MediaChapter other) {
        return other != null && other.owner == owner && other.index == index && other.timeUs == timeUs;
    }
}
