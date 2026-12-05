package com.dailybrew.ordertool.service;

import java.time.Clock;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import com.dailybrew.ordertool.domain.Order;

/**
 * Owns "how old is this order" and "is it late".
 *
 * <p>Both the flag list and the suggested reply need the same 7-day rule. Keeping
 * it here means the badge on a ticket and the row in the flag list can never
 * disagree, and there is one place to change the threshold.
 */
@Component
public class ShipmentAge {

    private final Clock clock;
    private final int staleDays;

    public ShipmentAge(Clock clock, @Value("${dailybrew.stale-shipment-days:7}") int staleDays) {
        this.clock = clock;
        this.staleDays = staleDays;
    }

    public LocalDateTime now() {
        return LocalDateTime.now(clock);
    }

    /** The moment before which a shipped order counts as late. */
    public LocalDateTime cutoff() {
        return now().minusDays(staleDays);
    }

    public long daysSince(LocalDateTime createdAt) {
        return ChronoUnit.DAYS.between(createdAt, now());
    }

    public int staleDays() {
        return staleDays;
    }

    /**
     * Late means: still shipped, and older than the delivery window.
     *
     * <p>{@code created_at} stands in for a shipped date because the export has no
     * {@code shipped_at} column. The UI says so, so nobody reads it as exact.
     */
    public boolean isLate(Order order) {
        return "shipped".equals(order.status()) && order.createdAt().isBefore(cutoff());
    }
}
