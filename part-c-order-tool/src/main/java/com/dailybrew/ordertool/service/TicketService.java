package com.dailybrew.ordertool.service;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import org.springframework.stereotype.Service;

import com.dailybrew.ordertool.domain.MultiTicketCustomer;
import com.dailybrew.ordertool.domain.OpenTicket;
import com.dailybrew.ordertool.domain.Order;
import com.dailybrew.ordertool.domain.PhoneTicketCount;
import com.dailybrew.ordertool.domain.Ticket;
import com.dailybrew.ordertool.repository.OrderRepository;
import com.dailybrew.ordertool.repository.TicketRepository;

@Service
public class TicketService {

    private final TicketRepository tickets;
    private final OrderRepository orders;
    private final ShipmentAge age;
    private final ReplyTemplates replies;

    public TicketService(
            TicketRepository tickets,
            OrderRepository orders,
            ShipmentAge age,
            ReplyTemplates replies
    ) {
        this.tickets = tickets;
        this.orders = orders;
        this.age = age;
        this.replies = replies;
    }

    /**
     * The queue: every open ticket, oldest first, each with the customer's latest
     * order, its age and a draft reply.
     *
     * <p>The latest orders are fetched in one query for all phones rather than one
     * query per ticket. The draft is built here rather than in the controller so
     * every consumer of the queue — the page and the API — sees the same text.
     */
    public List<OpenTicket> openQueue() {
        List<Ticket> open = tickets.findOpen();
        if (open.isEmpty()) {
            return List.of();
        }
        Set<String> phones = open.stream()
                .map(Ticket::customerPhone)
                .collect(Collectors.toCollection(LinkedHashSet::new));
        Map<String, Order> latest = orders.findLatestByPhones(phones);

        return open.stream()
                .map(ticket -> toQueueRow(ticket, latest.get(ticket.customerPhone())))
                .toList();
    }

    public List<MultiTicketCustomer> customersWithMultipleOpenTickets() {
        List<PhoneTicketCount> counts = tickets.findPhonesWithMultipleOpenTickets();
        if (counts.isEmpty()) {
            return List.of();
        }
        Set<String> phones = counts.stream()
                .map(PhoneTicketCount::customerPhone)
                .collect(Collectors.toCollection(LinkedHashSet::new));
        Map<String, Order> latest = orders.findLatestByPhones(phones);

        return counts.stream()
                .map(count -> {
                    Order order = latest.get(count.customerPhone());
                    String name = order == null ? null : order.customerName();
                    return new MultiTicketCustomer(count.customerPhone(), name, count.openTickets());
                })
                .toList();
    }

    private OpenTicket toQueueRow(Ticket ticket, Order order) {
        if (order == null) {
            // No order for this phone: the draft asks for the order ID instead of
            // inventing a status, and no flag can be computed from nothing.
            return new OpenTicket(ticket, null, false, 0, ReplyTemplates.NO_ORDER);
        }
        boolean late = age.isLate(order);
        return new OpenTicket(
                ticket,
                order,
                late,
                age.daysSince(order.createdAt()),
                replies.suggest(order, late)
        );
    }
}
