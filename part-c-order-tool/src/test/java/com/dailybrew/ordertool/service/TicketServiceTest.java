package com.dailybrew.ordertool.service;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import com.dailybrew.ordertool.domain.MultiTicketCustomer;
import com.dailybrew.ordertool.domain.OpenTicket;

@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:sqlite:target/test-fixture.db",
        "dailybrew.data-dir=src/test/resources/fixtures",
        "dailybrew.now=2026-12-05T00:00:00"
})
class TicketServiceTest {

    @Autowired
    private TicketService tickets;

    @Test
    @DisplayName("the queue holds open tickets only, oldest first")
    void queueHasOnlyOpenTicketsOldestFirst() {
        List<OpenTicket> queue = tickets.openQueue();

        assertThat(queue)
                .extracting(view -> view.ticket().ticketId())
                .containsExactly("T9005", "T9001", "T9002", "T9003");
        assertThat(queue)
                .allSatisfy(view -> assertThat(view.ticket().status()).isEqualTo("open"));
    }

    @Test
    @DisplayName("every queued ticket carries the customer's latest order")
    void eachTicketCarriesTheLatestOrder() {
        List<OpenTicket> queue = tickets.openQueue();

        OpenTicket asha = byTicketId(queue, "T9001");
        assertThat(asha.latestOrder()).isNotNull();
        assertThat(asha.latestOrder().orderId()).isEqualTo("DB90003");
        assertThat(asha.latestOrder().status()).isEqualTo("delivered");

        // Rohit's only order, and a returned one.
        OpenTicket rohit = byTicketId(queue, "T9003");
        assertThat(rohit.latestOrder().orderId()).isEqualTo("DB90004");
        assertThat(rohit.latestOrder().status()).isEqualTo("returned");

        // Meera has one order and it is late-shipped.
        OpenTicket meera = byTicketId(queue, "T9005");
        assertThat(meera.latestOrder().orderId()).isEqualTo("DB90005");
        assertThat(meera.latestOrder().status()).isEqualTo("shipped");
    }

    @Test
    @DisplayName("a closed ticket does not appear in the queue")
    void closedTicketsAreExcluded() {
        assertThat(tickets.openQueue())
                .extracting(view -> view.ticket().ticketId())
                .doesNotContain("T9004");
    }

    @Test
    @DisplayName("only customers with more than one open ticket are flagged")
    void flagsCustomersWithMultipleOpenTickets() {
        List<MultiTicketCustomer> flagged = tickets.customersWithMultipleOpenTickets();

        assertThat(flagged).containsExactly(
                new MultiTicketCustomer("9876500011", "Asha R", 2)
        );
    }

    @Test
    @DisplayName("every queued ticket carries a non-blank draft reply")
    void everyTicketHasADraftReply() {
        assertThat(tickets.openQueue()).allSatisfy(view -> {
            assertThat(view.latestOrder()).isNotNull();
            assertThat(view.suggestedReply()).isNotBlank();
        });
    }

    @Test
    @DisplayName("a late shipment gets the extra apology and its age")
    void lateShipmentGetsTheApology() {
        OpenTicket meera = byTicketId(tickets.openQueue(), "T9005");

        assertThat(meera.late()).isTrue();
        assertThat(meera.daysSinceCreated()).isEqualTo(24);
        assertThat(meera.suggestedReply()).contains("priority check", "AWB DL883400");
    }

    @Test
    @DisplayName("a delivered order is not treated as late")
    void deliveredOrderIsNotLate() {
        OpenTicket asha = byTicketId(tickets.openQueue(), "T9001");

        assertThat(asha.late()).isFalse();
        assertThat(asha.suggestedReply()).doesNotContain("priority check");
    }

    private static OpenTicket byTicketId(List<OpenTicket> queue, String ticketId) {
        return queue.stream()
                .filter(view -> view.ticket().ticketId().equals(ticketId))
                .findFirst()
                .orElseThrow(() -> new AssertionError("ticket " + ticketId + " not in queue"));
    }
}
