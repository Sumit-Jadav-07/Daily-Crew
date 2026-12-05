package com.dailybrew.ordertool.domain;

/**
 * A shipped order that has not been delivered within the expected window.
 *
 * <p>{@code daysSinceCreated} is measured from {@code created_at}, because the
 * CSV has no {@code shipped_at} column. It is named for what it measures, not
 * for what it approximates. The UI says so, so nobody reads the number as an
 * exact courier timestamp.
 */
public record FlaggedOrder(Order order, long daysSinceCreated) {
}
