package com.dailybrew.ordertool.domain;

/**
 * One row of the open-ticket queue: the ticket, the customer's most recent order,
 * and the draft reply support can send or edit.
 *
 * <p>{@code latestOrder} is null only if a ticket's phone has no orders at all,
 * which the generated data does not contain but a hand-edited CSV could.
 *
 * <p>{@code daysSinceCreated} is deliberately not called "days since shipped":
 * for a delivered or returned order it is just the age of the order, and the CSV
 * has no shipped date to measure from.
 */
public record OpenTicket(
        Ticket ticket,
        Order latestOrder,
        boolean late,
        long daysSinceCreated,
        String suggestedReply
) {
}
