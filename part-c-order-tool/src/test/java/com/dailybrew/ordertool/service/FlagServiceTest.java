package com.dailybrew.ordertool.service;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import com.dailybrew.ordertool.domain.FlaggedOrder;

@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:sqlite:target/test-fixture.db",
        "dailybrew.data-dir=src/test/resources/fixtures",
        "dailybrew.now=2026-12-05T00:00:00"
})
class FlagServiceTest {

    @Autowired
    private FlagService flags;

    @Test
    @DisplayName("only shipped orders older than 7 days are flagged, oldest first")
    void flagsOnlyLateShipments() {
        assertThat(flags.lateShipments())
                .extracting(flagged -> flagged.order().orderId())
                .containsExactly("DB90005", "DB90001");
    }

    @Test
    @DisplayName("age is measured from created_at, the only date the CSV has")
    void measuresAgeFromCreatedAt() {
        // Full days elapsed, not calendar-date differences: DB90005 was created
        // 2026-11-10T09:00 and the clock is 2026-12-05T00:00, so 24 days and 15
        // hours have passed, which is 24 whole days.
        assertThat(flags.lateShipments())
                .extracting(FlaggedOrder::daysSinceCreated)
                .containsExactly(24L, 14L);
    }

    @Test
    @DisplayName("delivered, returned, packed and recent orders are never flagged")
    void ignoresEverythingElse() {
        assertThat(flags.lateShipments())
                .extracting(flagged -> flagged.order().status())
                .containsOnly("shipped");
        assertThat(flags.lateShipments())
                .extracting(flagged -> flagged.order().orderId())
                // DB90007 is delivered and old, DB90006 is shipped but 1 day old.
                .doesNotContain("DB90007", "DB90006", "DB90002", "DB90004");
    }
}
