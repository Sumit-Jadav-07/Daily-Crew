package com.dailybrew.ordertool.domain;

import java.time.LocalDateTime;

/** One row of {@code data/tickets.csv}. */
public record Ticket(
        String ticketId,
        String customerPhone,
        LocalDateTime createdAt,
        String channel,
        String message,
        String status
) {
}
