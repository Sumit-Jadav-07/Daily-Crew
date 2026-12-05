package com.dailybrew.ordertool.domain;

/** A customer with more than one open ticket — the queue's repeat complainers. */
public record MultiTicketCustomer(String customerPhone, String customerName, int openTickets) {
}
