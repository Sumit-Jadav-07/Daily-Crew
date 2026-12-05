package com.dailybrew.ordertool.web;

import java.util.List;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.dailybrew.ordertool.domain.FlaggedOrder;
import com.dailybrew.ordertool.domain.MultiTicketCustomer;
import com.dailybrew.ordertool.service.FlagService;

@RestController
@RequestMapping("/api/flags")
public class FlagController {

    private final FlagService flags;

    public FlagController(FlagService flags) {
        this.flags = flags;
    }

    /**
     * Both flags in one response.
     *
     * <p>{@code staleShipmentDays} is included so the page can print the real
     * threshold instead of hard-coding "7" and lying if the property changes.
     */
    @GetMapping
    public FlagsResponse flags() {
        return new FlagsResponse(
                flags.staleShipmentDays(),
                flags.lateShipments(),
                flags.customersWithMultipleOpenTickets()
        );
    }

    public record FlagsResponse(
            int staleShipmentDays,
            List<FlaggedOrder> lateShipments,
            List<MultiTicketCustomer> multiTicketCustomers
    ) {
    }
}
