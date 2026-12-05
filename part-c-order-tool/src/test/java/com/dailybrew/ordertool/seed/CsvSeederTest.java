package com.dailybrew.ordertool.seed;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.Map;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:sqlite:target/test-fixture.db",
        "dailybrew.data-dir=src/test/resources/fixtures",
        "dailybrew.now=2026-12-05T00:00:00"
})
class CsvSeederTest {

    @Autowired
    private CsvSeeder seeder;

    @Autowired
    private JdbcTemplate jdbc;

    @Test
    @DisplayName("both files are loaded on boot")
    void loadsBothFiles() {
        assertThat(count("orders")).isEqualTo(7);
        assertThat(count("tickets")).isEqualTo(5);
    }

    @Test
    @DisplayName("empty courier and AWB cells become NULL, not empty strings")
    void storesBlankCellsAsNull() {
        Map<String, Object> packed = jdbc.queryForMap(
                "SELECT courier, awb FROM orders WHERE order_id = 'DB90002'");

        assertThat(packed.get("courier")).isNull();
        assertThat(packed.get("awb")).isNull();

        // The CHECK constraint in schema.sql only accepts this shape, so a
        // regression here fails the insert instead of corrupting the data.
        Integer packedRows = jdbc.queryForObject(
                "SELECT COUNT(*) FROM orders WHERE status = 'packed'"
                        + " AND courier IS NULL AND awb IS NULL",
                Integer.class);
        assertThat(packedRows).isEqualTo(1);
    }

    @Test
    @DisplayName("shipped rows keep their courier and AWB")
    void keepsTrackingDetails() {
        Map<String, Object> shipped = jdbc.queryForMap(
                "SELECT courier, awb FROM orders WHERE order_id = 'DB90001'");

        assertThat(shipped.get("courier")).isEqualTo("Delhivery");
        assertThat(shipped.get("awb")).isEqualTo("DL883201");
    }

    @Test
    @DisplayName("re-seeding replaces the rows instead of duplicating them")
    void reseedingIsIdempotent() throws Exception {
        seeder.run(null);

        assertThat(count("orders")).isEqualTo(7);
        assertThat(count("tickets")).isEqualTo(5);
    }

    private int count(String table) {
        Integer value = jdbc.queryForObject("SELECT COUNT(*) FROM " + table, Integer.class);
        return value == null ? 0 : value;
    }
}
