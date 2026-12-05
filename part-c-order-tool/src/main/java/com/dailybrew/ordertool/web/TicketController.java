package com.dailybrew.ordertool.web;

import java.util.List;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.dailybrew.ordertool.domain.OpenTicket;
import com.dailybrew.ordertool.service.TicketService;

@RestController
@RequestMapping("/api/tickets")
public class TicketController {

    private final TicketService tickets;

    public TicketController(TicketService tickets) {
        this.tickets = tickets;
    }

    /** Open tickets, oldest first, each with the latest order and a draft reply. */
    @GetMapping("/open")
    public List<OpenTicket> open() {
        return tickets.openQueue();
    }
}
