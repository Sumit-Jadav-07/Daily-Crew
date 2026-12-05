package com.dailybrew.ordertool.web;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.http.ResponseEntity;

import com.fasterxml.jackson.databind.JsonNode;

/**
 * Full-stack HTTP test against the fixture dataset: real controller, real service,
 * real SQLite, real JSON. Only the port is random.
 */
@SpringBootTest(
        webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {
                "spring.datasource.url=jdbc:sqlite:target/test-api.db",
                "dailybrew.data-dir=src/test/resources/fixtures",
                "dailybrew.now=2026-12-05T00:00:00"
        }
)
class ApiTest {

    @Autowired
    private TestRestTemplate http;

    @Test
    @DisplayName("GET /api/search with a phone returns all orders, newest first")
    void searchByPhone() {
        JsonNode body = get("/api/search?q={q}", "+91 98765 00011");

        assertThat(body.path("matchedBy").asText()).isEqualTo("PHONE");
        assertThat(body.path("customerPhone").asText()).isEqualTo("9876500011");
        assertThat(body.path("customerName").asText()).isEqualTo("Asha R");
        assertThat(body.path("orders")).hasSize(3);
        assertThat(body.path("orders").get(0).path("orderId").asText()).isEqualTo("DB90003");
        assertThat(body.path("orders").get(1).path("orderId").asText()).isEqualTo("DB90002");
        assertThat(body.path("orders").get(2).path("orderId").asText()).isEqualTo("DB90001");
    }

    @Test
    @DisplayName("timestamps are ISO strings, not epoch numbers")
    void timestampsAreIso() {
        JsonNode body = get("/api/search?q={q}", "9876500011");

        assertThat(body.path("orders").get(0).path("createdAt").asText())
                .isEqualTo("2026-12-03T18:00:00");
    }

    @Test
    @DisplayName("GET /api/search accepts a lowercase order ID")
    void searchByOrderId() {
        JsonNode body = get("/api/search?q={q}", "db90002");

        assertThat(body.path("matchedBy").asText()).isEqualTo("ORDER_ID");
        assertThat(body.path("customerPhone").asText()).isEqualTo("9876500011");
        assertThat(body.path("orders")).hasSize(3);
    }

    @Test
    @DisplayName("GET /api/search accepts a lowercase AWB")
    void searchByAwb() {
        JsonNode body = get("/api/search?q={q}", "dl883355");

        assertThat(body.path("matchedBy").asText()).isEqualTo("AWB");
        assertThat(body.path("customerPhone").asText()).isEqualTo("9876500022");
        assertThat(body.path("orders")).hasSize(1);
    }

    @Test
    @DisplayName("an unknown key is a normal empty answer, not a 404")
    void searchWithNoMatch() {
        JsonNode body = get("/api/search?q={q}", "DB99999");

        assertThat(body.path("matchedBy").asText()).isEqualTo("NONE");
        assertThat(body.path("orders")).isEmpty();
    }

    @Test
    @DisplayName("a missing q is a client error")
    void searchWithoutQueryIsRejected() {
        ResponseEntity<String> response = http.getForEntity("/api/search", String.class);

        assertThat(response.getStatusCode().value()).isEqualTo(400);
    }

    @Test
    @DisplayName("GET /api/tickets/open returns the queue with draft replies")
    void openTickets() {
        JsonNode queue = get("/api/tickets/open");

        assertThat(queue).hasSize(4);
        assertThat(queue.get(0).path("ticket").path("ticketId").asText()).isEqualTo("T9005");

        JsonNode meera = find(queue, "T9005");
        assertThat(meera.path("late").asBoolean()).isTrue();
        assertThat(meera.path("daysSinceCreated").asLong()).isEqualTo(24);
        assertThat(meera.path("suggestedReply").asText())
                .contains("priority check", "AWB DL883400");
        assertThat(meera.path("latestOrder").path("orderId").asText()).isEqualTo("DB90005");

        JsonNode asha = find(queue, "T9001");
        assertThat(asha.path("late").asBoolean()).isFalse();
        assertThat(asha.path("suggestedReply").asText())
                .startsWith("Hi Asha")
                .contains("as delivered")
                .doesNotContain("priority check");
    }

    @Test
    @DisplayName("GET /api/flags returns both flags and the threshold")
    void flags() {
        JsonNode body = get("/api/flags");

        assertThat(body.path("staleShipmentDays").asInt()).isEqualTo(7);

        assertThat(body.path("lateShipments")).hasSize(2);
        assertThat(body.path("lateShipments").get(0).path("order").path("orderId").asText())
                .isEqualTo("DB90005");
        assertThat(body.path("lateShipments").get(0).path("daysSinceCreated").asLong())
                .isEqualTo(24);
        assertThat(body.path("lateShipments").get(1).path("order").path("orderId").asText())
                .isEqualTo("DB90001");

        assertThat(body.path("multiTicketCustomers")).hasSize(1);
        JsonNode asha = body.path("multiTicketCustomers").get(0);
        assertThat(asha.path("customerPhone").asText()).isEqualTo("9876500011");
        assertThat(asha.path("customerName").asText()).isEqualTo("Asha R");
        assertThat(asha.path("openTickets").asInt()).isEqualTo(2);
    }

    private JsonNode get(String url, Object... uriVariables) {
        JsonNode body = http.getForObject(url, JsonNode.class, uriVariables);
        assertThat(body).as("response body for " + url).isNotNull();
        return body;
    }

    private static JsonNode find(JsonNode queue, String ticketId) {
        for (JsonNode node : queue) {
            if (ticketId.equals(node.path("ticket").path("ticketId").asText())) {
                return node;
            }
        }
        throw new AssertionError("ticket " + ticketId + " not in the queue");
    }
}
