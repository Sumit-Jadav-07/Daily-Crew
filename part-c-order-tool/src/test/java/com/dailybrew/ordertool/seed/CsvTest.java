package com.dailybrew.ordertool.seed;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class CsvTest {

    @TempDir
    Path dir;

    @Test
    @DisplayName("a quoted field may contain the delimiter")
    void keepsCommasInsideQuotes() throws Exception {
        List<List<String>> rows = read("""
                id,items,total
                DB1,"Beans 250g x1, Instant Coffee x2",897
                """);

        assertThat(rows).hasSize(2);
        assertThat(rows.get(1)).containsExactly("DB1", "Beans 250g x1, Instant Coffee x2", "897");
    }

    @Test
    @DisplayName("doubled quotes are one literal quote")
    void unescapesDoubledQuotes() throws Exception {
        List<List<String>> rows = read("""
                id,message
                T1,"he said ""send it"" twice"
                """);

        assertThat(rows.get(1).get(1)).isEqualTo("he said \"send it\" twice");
    }

    @Test
    @DisplayName("CRLF and a missing final newline are both fine")
    void handlesCrlfAndNoTrailingNewline() throws Exception {
        List<List<String>> rows = read("id,status\r\nDB1,packed\r\nDB2,shipped");

        assertThat(rows).hasSize(3);
        assertThat(rows.get(1)).containsExactly("DB1", "packed");
        assertThat(rows.get(2)).containsExactly("DB2", "shipped");
    }

    @Test
    @DisplayName("blank lines do not become rows")
    void skipsBlankLines() throws Exception {
        List<List<String>> rows = read("id,status\nDB1,packed\n\n");

        assertThat(rows).hasSize(2);
    }

    @Test
    @DisplayName("empty fields survive as empty strings, not as missing columns")
    void keepsEmptyFields() throws Exception {
        List<List<String>> rows = read("id,courier,awb\nDB1,,,560034\n");

        // id,courier,awb,plus a fourth field: the row is short, which the seeder
        // reports rather than guessing. Here we only assert the parser's output.
        assertThat(rows.get(1)).containsExactly("DB1", "", "", "560034");
    }

    @Test
    @DisplayName("an unclosed quote is an error, not silent truncation")
    void rejectsUnclosedQuote() throws Exception {
        Path file = write("id,items\nDB1,\"Beans 250g x1\n");

        assertThatThrownBy(() -> Csv.readAll(file))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("Unclosed quoted field");
    }

    private List<List<String>> read(String content) throws Exception {
        return Csv.readAll(write(content));
    }

    private Path write(String content) throws Exception {
        Path file = dir.resolve("test.csv");
        Files.writeString(file, content, StandardCharsets.UTF_8);
        return file;
    }
}
