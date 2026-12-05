package com.dailybrew.ordertool;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.Set;
import java.util.stream.Collectors;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import com.dailybrew.ordertool.domain.MultiTicketCustomer;
import com.dailybrew.ordertool.domain.OpenTicket;
import com.dailybrew.ordertool.domain.Order;
import com.dailybrew.ordertool.domain.SearchResult;
import com.dailybrew.ordertool.service.FlagService;
import com.dailybrew.ordertool.service.SearchService;
import com.dailybrew.ordertool.service.TicketService;

/**
 * Loads the real generated dataset, so this fails if seed.py was never run or if
 * the CSVs stopped being loadable.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:sqlite:target/test-real.db",
        "dailybrew.data-dir=data",
        "dailybrew.now=2026-12-05T00:00:00"
})
class RealDatasetTest {

    @Autowired
    private JdbcTemplate jdbc;

    @Autowired
    private SearchService search;

    @Autowired
    private TicketService tickets;

    @Autowired
    private FlagService flags;

    @Test
    @DisplayName("the generated dataset loads on boot")
    void loadsTheGeneratedDataset() {
        assertThat(jdbc.queryForObject("SELECT COUNT(*) FROM orders", Integer.class)).isEqualTo(1000);
        assertThat(jdbc.queryForObject("SELECT COUNT(*) FROM tickets", Integer.class)).isEqualTo(28);
    }

    @Test
    @DisplayName("Asha, the given customer, is the end-to-end demo case")
    void ashaIsTheDemoCase() {
        SearchResult result = search.search("+91 98765 00011");

        assertThat(result.matchedBy()).isEqualTo(SearchResult.MatchedBy.PHONE);
        assertThat(result.orders()).hasSize(4);
        assertThat(result.orders())
                .extracting(Order::orderId)
                .contains("DB10231", "DB10233");
    }

    @Test
    @DisplayName("both flags have data in the generated dataset")
    void bothFlagsHaveData() {
        assertThat(flags.lateShipments()).isNotEmpty();
        assertThat(flags.customersWithMultipleOpenTickets())
                .extracting(MultiTicketCustomer::customerPhone)
                .contains("9876500011");
    }

    @Test
    @DisplayName("every open ticket resolves to a real order")
    void everyOpenTicketHasAnOrder() {
        assertThat(tickets.openQueue())
                .isNotEmpty()
                .allSatisfy(view -> assertThat(view.latestOrder()).isNotNull());
    }

    @Test
    @DisplayName("every open ticket in the real data gets a non-blank draft")
    void everyOpenTicketHasADraft() {
        assertThat(tickets.openQueue()).allSatisfy(view -> {
            assertThat(view.suggestedReply()).isNotBlank();
            assertThat(view.daysSinceCreated()).isGreaterThanOrEqualTo(0);
        });
    }

    @Test
    @DisplayName("a ticket's late badge agrees with the late-shipment flag list")
    void lateBadgeAgreesWithTheFlagList() {
        Set<String> flagged = flags.lateShipments().stream()
                .map(flaggedOrder -> flaggedOrder.order().orderId())
                .collect(Collectors.toSet());

        assertThat(tickets.openQueue())
                .filteredOn(OpenTicket::late)
                .isNotEmpty()
                .allSatisfy(view -> assertThat(flagged).contains(view.latestOrder().orderId()));
    }
}
