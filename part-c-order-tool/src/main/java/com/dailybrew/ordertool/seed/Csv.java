package com.dailybrew.ordertool.seed;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/**
 * A minimal RFC 4180 reader for the two seed files.
 *
 * <p>Hand-written on purpose: the approved dependency list has no CSV library,
 * and the files are ours, so the only real requirement is quoted fields
 * containing commas — which the {@code items} column does.
 */
public final class Csv {

    private Csv() {
    }

    /**
     * @return every row as a list of fields; blank lines are skipped
     * @throws IllegalStateException if a quoted field is never closed
     */
    public static List<List<String>> readAll(Path path) throws IOException {
        String text = Files.readString(path, StandardCharsets.UTF_8);
        if (!text.isEmpty() && text.charAt(0) == '\uFEFF') {
            text = text.substring(1);
        }

        List<List<String>> rows = new ArrayList<>();
        List<String> row = new ArrayList<>();
        StringBuilder field = new StringBuilder();
        boolean inQuotes = false;

        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);

            if (inQuotes) {
                if (c == '"') {
                    if (i + 1 < text.length() && text.charAt(i + 1) == '"') {
                        field.append('"');
                        i++;
                    } else {
                        inQuotes = false;
                    }
                } else {
                    field.append(c);
                }
                continue;
            }

            switch (c) {
                case '"' -> inQuotes = true;
                case ',' -> {
                    row.add(field.toString());
                    field.setLength(0);
                }
                case '\n' -> {
                    row.add(field.toString());
                    field.setLength(0);
                    addRow(rows, row);
                    row = new ArrayList<>();
                }
                case '\r' -> {
                    // part of a CRLF pair; the \n case ends the row
                }
                default -> field.append(c);
            }
        }

        if (inQuotes) {
            throw new IllegalStateException("Unclosed quoted field in " + path.getFileName());
        }
        if (field.length() > 0 || !row.isEmpty()) {
            row.add(field.toString());
            addRow(rows, row);
        }
        return rows;
    }

    private static void addRow(List<List<String>> rows, List<String> row) {
        // A trailing newline produces a final empty row, not real data.
        if (row.size() == 1 && row.get(0).isBlank()) {
            return;
        }
        rows.add(row);
    }
}
