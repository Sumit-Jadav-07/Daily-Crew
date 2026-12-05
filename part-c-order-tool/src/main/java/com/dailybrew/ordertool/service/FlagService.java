package com.dailybrew.ordertool.service;

import java.util.List;

import org.springframework.stereotype.Service;

import com.dailybrew.ordertool.domain.FlaggedOrder;
import com.dailybrew.ordertool.domain.MultiTicketCustomer;
import com.dailybrew.ordertool.repository.OrderRepository;

@Service
public class FlagService {

    private final OrderRepository orders;
    private final TicketService tickets;
    private final ShipmentAge age;

    public FlagService(OrderRepository orders, TicketService tickets, ShipmentAge age) {
        this.orders = orders;
        this.tickets = tickets;
        this.age = age;
    }

    /**
     * Shipped orders past the delivery window.
     *
     * <p>"Not delivered" is implied by the status still being {@code shipped}, so
     * there is no second condition that could disagree with the first. The cutoff
     * and the age come from {@link ShipmentAge}, the same component the ticket
     * queue uses, so the badge on a ticket and the row here cannot disagree.
     */
    public List<FlaggedOrder> lateShipments() {
        return orders.findShippedBefore(age.cutoff()).stream()
                .map(order -> new FlaggedOrder(order, age.daysSince(order.createdAt())))
                .toList();
    }

    public List<MultiTicketCustomer> customersWithMultipleOpenTickets() {
        return tickets.customersWithMultipleOpenTickets();
    }

    public int staleShipmentDays() {
        return age.staleDays();
    }
}
