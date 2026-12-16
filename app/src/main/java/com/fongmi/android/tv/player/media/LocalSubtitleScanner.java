package com.fongmi.android.tv.player.media;

import android.net.Uri;
import android.webkit.MimeTypeMap;

import com.fongmi.android.tv.bean.Sub;
import com.fongmi.android.tv.utils.FileChooser;
import com.fongmi.android.tv.utils.SubtitleFile;
import com.github.catvod.utils.UriUtil;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

public final class LocalSubtitleScanner {

    private LocalSubtitleScanner() {
    }

    public static List<Sub> scan(String url) {
        return findFiles(url).stream().map(LocalSubtitleScanner::toSub).toList();
    }

    static List<File> findFiles(String url) {
        File video = FileChooser.getLocalFile(UriUtil.uri(url));
        return video == null ? List.of() : findFiles(video);
    }

    static List<File> findFiles(File video) {
        File parent = video.isFile() ? video.getParentFile() : null;
        File[] files = parent == null ? null : parent.listFiles();
        if (files == null) return List.of();
        String videoName = stem(video.getName());
        List<File> regular = Arrays.stream(files).filter(File::isFile).toList();
        List<File> subtitles = regular.stream().filter(file -> SubtitleFile.isSubtitle(file.getName())).toList();
        if (subtitles.isEmpty()) return List.of();

        Set<String> videoNames = new HashSet<>();
        videoNames.add(videoName);
        for (File file : regular) if (isMediaSource(file.getName())) videoNames.add(stem(file.getName()));

        List<File> matching = new ArrayList<>();
        List<File> fallback = new ArrayList<>();
        for (File subtitle : subtitles) {
            String owner = findOwner(stem(subtitle.getName()), videoNames);
            if (videoName.equals(owner)) matching.add(subtitle);
            else if (owner == null) fallback.add(subtitle);
        }
        List<File> selected = matching.isEmpty() ? fallback : matching;
        return selected.stream().sorted(Comparator.comparingInt((File file) -> stem(file.getName()).equals(videoName) ? 0 : 1).thenComparing(File::getName, String.CASE_INSENSITIVE_ORDER)).toList();
    }

    // Prefer the longest matching video stem; a subtitle for Movie.Part2
    // should not get attached to Movie even though both stems are prefixes.
    private static String findOwner(String name, Set<String> videoNames) {
        while (true) {
            if (videoNames.contains(name)) return name;
            int dot = name.lastIndexOf('.');
            if (dot < 0) return null;
            name = name.substring(0, dot);
        }
    }

    private static boolean isMediaSource(String name) {
        int dot = name.lastIndexOf('.');
        if (dot < 0) return false;
        String extension = name.substring(dot + 1).trim().toLowerCase(Locale.ROOT);
        return switch (extension) {
            // These playable entries do not always have a video/* MIME type.
            case "divx", "h264", "h265", "hevc", "iso", "m3u8", "mpd", "ogm",
                    "rm", "rmvb", "strm", "vob" -> true;
            default -> {
                String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension);
                yield mime != null && mime.startsWith("video/");
            }
        };
    }

    private static String stem(String name) {
        return removeExtension(name).toLowerCase(Locale.ROOT);
    }

    private static String removeExtension(String name) {
        int index = name.lastIndexOf('.');
        return index < 0 ? name : name.substring(0, index);
    }

    private static Sub toSub(File file) {
        String name = removeExtension(file.getName());
        return Sub.from(name, Uri.fromFile(file).toString(), "", SubtitleFile.getMimeType(file.getName()));
    }
}
