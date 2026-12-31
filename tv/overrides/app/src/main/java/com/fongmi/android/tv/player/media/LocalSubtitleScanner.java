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
        try {
            return findFiles(url).stream().map(LocalSubtitleScanner::toSub).toList();
        } catch (SecurityException unavailable) {
            // Companion discovery is optional, not a requirement for the selected video.
            return List.of();
        }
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
        java.util.Map<String, Set<String>> foldedNames = new java.util.HashMap<>();
        for (String name : videoNames) {
            foldedNames.computeIfAbsent(fold(name), ignored -> new HashSet<>()).add(name);
        }

        List<File> matching = new ArrayList<>();
        List<File> fallback = new ArrayList<>();
        for (File subtitle : subtitles) {
            Set<String> owners = findOwners(stem(subtitle.getName()), videoNames, foldedNames);
            if (owners.size() == 1 && owners.contains(videoName)) matching.add(subtitle);
            else if (owners.isEmpty()) fallback.add(subtitle);
        }
        // Unnamed companions can be shared by container copies of one logical
        // title, but cannot be automatically assigned to a particular movie
        // when multiple distinct video stems are present.
        List<File> selected = matching.isEmpty() && videoNames.size() == 1 ? fallback : matching;
        return selected.stream().sorted(Comparator.comparingInt((File file) -> fold(stem(file.getName())).equals(fold(videoName)) ? 0 : 1)
                .thenComparing(File::getName, String.CASE_INSENSITIVE_ORDER).thenComparing(File::getName)).toList();
    }

    // Longest stem wins before case preference: an exact-case shorter stem
    // cannot take Movie.Part2's qualified subtitle. At the same stem length,
    // exact case wins; a folded match with several exact owners is ambiguous.
    private static Set<String> findOwners(String name, Set<String> videoNames, java.util.Map<String, Set<String>> foldedNames) {
        while (true) {
            if (videoNames.contains(name)) return Set.of(name);
            Set<String> owners = foldedNames.get(fold(name));
            if (owners != null) return owners;
            int dot = name.lastIndexOf('.');
            if (dot < 0) return Set.of();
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
        return removeExtension(name);
    }

    private static String fold(String name) {
        return name.toLowerCase(Locale.ROOT);
    }

    private static String removeExtension(String name) {
        int index = name.lastIndexOf('.');
        return index == -1 ? name : name.substring(0, index);
    }

    private static Sub toSub(File file) {
        String name = stem(file.getName());
        return Sub.from(name, Uri.fromFile(file).toString(), "", SubtitleFile.getMimeType(file.getName()));
    }
}
