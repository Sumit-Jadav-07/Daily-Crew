package com.dailybrew.ordertool.domain;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;

/**
 * The canonical timestamp format used in the database and the CSV files.
 *
 * <p>Fixed width on purpose: {@code created_at} is stored as TEXT, so "newest
 * first" and "older than N days" are plain string comparisons that an index can
 * serve. A variable-width format such as {@code LocalDateTime.toString()} would
 * silently break those comparisons.
 */
public final class Timestamps {

    private static final DateTimeFormatter FORMAT =
            DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss");

    private Timestamps() {
    }

    public static String format(LocalDateTime value) {
        return value.format(FORMAT);
    }

    public static LocalDateTime parse(String value) {
        return LocalDateTime.parse(value, FORMAT);
    }
}
