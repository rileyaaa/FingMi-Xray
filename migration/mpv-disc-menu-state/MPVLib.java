package is.xyz.mpv;
final public class MPVLib {
  public static class MpvEvent {
    public static final int MPV_EVENT_START_FILE = 6, MPV_EVENT_END_FILE = 7, MPV_EVENT_FILE_LOADED = 8, MPV_EVENT_SEEK = 20, MPV_EVENT_PLAYBACK_RESTART = 21;
  }
  public static class MpvEndFileReason {
    public static final int MPV_END_FILE_REASON_EOF = 0, MPV_END_FILE_REASON_STOP = 2, MPV_END_FILE_REASON_REDIRECT = 5;
  }
}
