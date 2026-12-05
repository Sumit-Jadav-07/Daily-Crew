package com.dailybrew.ordertool.service;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.LocalDateTime;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.dailybrew.ordertool.domain.Order;

/** Pure unit test: no Spring, no database, every expected string visible. */
class ReplyTemplatesTest {

    private final ReplyTemplates replies = new ReplyTemplates();

    @Test
    @DisplayName("a packed order is told it has not shipped yet")
    void packedReply() {
        String reply = replies.suggest(order("packed", null, null, 540), false);

        assertThat(reply)
                .startsWith("Hi Asha")
                .contains("DB90001", "packed", "1-2 business days")
                // It may promise an AWB, but it must not quote one.
                .doesNotContain("DL883201", "Delhivery");
    }

    @Test
    @DisplayName("a shipped order gets the courier and the AWB")
    void shippedReply() {
        String reply = replies.suggest(order("shipped", "Delhivery", "DL883201", 540), false);

        assertThat(reply).contains("on the way with Delhivery", "AWB DL883201", "3-7 business days");
    }

    @Test
    @DisplayName("a shipped order with no AWB promises one instead of printing null")
    void shippedReplyWithoutAwb() {
        String reply = replies.suggest(order("shipped", "Delhivery", null, 540), false);

        assertThat(reply)
                .contains("tracking number will follow")
                .doesNotContain("null", "AWB .");
    }

    @Test
    @DisplayName("a delivered reply does not invent a delivery date from created_at")
    void deliveredReply() {
        String reply = replies.suggest(order("delivered", "BlueDart", "BD772110", 798), false);

        assertThat(reply)
                .contains("as delivered", "courier investigation")
                // created_at is the order date, not the delivery date; the reply
                // must not state it as one.
                .doesNotContain("20 Nov 2026", "delivered on");
    }

    @Test
    @DisplayName("a returned order is quoted the refund in rupees")
    void returnedReply() {
        String reply = replies.suggest(order("returned", "Delhivery", "DL883355", 1299), false);

        assertThat(reply).contains("return", "\u20B91,299", "5-7 working days");
    }

    @Test
    @DisplayName("late appends the apology after the normal reply, never replaces it")
    void lateAppendsApology() {
        String base = replies.suggest(order("shipped", "Delhivery", "DL883201", 540), false);
        String late = replies.suggest(order("shipped", "Delhivery", "DL883201", 540), true);

        assertThat(late).startsWith(base);
        assertThat(late).contains("past our 3-7 day window", "priority check with Delhivery");
    }

    @Test
    @DisplayName("a missing name becomes 'there', not 'Hi ,'")
    void missingName() {
        Order noName = new Order("DB90001", "9876500011", null,
                LocalDateTime.of(2026, 11, 20, 10, 12), "packed", null, null, "560034", "Beans", 399);

        assertThat(replies.suggest(noName, false)).startsWith("Hi there,");
    }

    @Test
    @DisplayName("an unknown status still gets a sentence, not an exception")
    void unknownStatus() {
        String reply = replies.suggest(order("lost", null, null, 100), false);

        assertThat(reply).isNotBlank().contains("checking this order");
    }

    private static Order order(String status, String courier, String awb, int total) {
        return new Order(
                "DB90001",
                "9876500011",
                "Asha R",
                LocalDateTime.of(2026, 11, 20, 10, 12),
                status,
                courier,
                awb,
                "560034",
                "Cold Brew 6-pack x1",
                total
        );
    }
}
