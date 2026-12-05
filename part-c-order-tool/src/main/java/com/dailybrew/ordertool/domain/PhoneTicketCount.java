package com.dailybrew.ordertool.domain;

/**
 * A phone number and how many open tickets it has.
 *
 * <p>Kept separate from {@link MultiTicketCustomer} because counting tickets and
 * looking up names are different queries; the service joins them.
 */
public record PhoneTicketCount(String customerPhone, int openTickets) {
}
