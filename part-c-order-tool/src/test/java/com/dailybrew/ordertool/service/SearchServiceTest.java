package com.dailybrew.ordertool.service;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.Optional;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

import com.dailybrew.ordertool.domain.Order;
import com.dailybrew.ordertool.domain.SearchResult;
import com.dailybrew.ordertool.domain.SearchResult.MatchedBy;

/**
 * Uses the small fixture dataset, not the generated 1,000 rows, so every
 * expected value below can be checked by hand.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:sqlite:target/test-fixture.db",
        "dailybrew.data-dir=src/test/resources/fixtures",
        "dailybrew.now=2026-12-05T00:00:00"
})
class SearchServiceTest {

    @Autowired
    private SearchService search;

    @Test
    @DisplayName("a phone number returns every order for that customer, newest first")
    void findsAllOrdersForAPhoneNewestFirst() {
        SearchResult result = search.search("9876500011");

        assertThat(result.matchedBy()).isEqualTo(MatchedBy.PHONE);
        assertThat(result.customerPhone()).isEqualTo("9876500011");
        assertThat(result.customerName()).isEqualTo("Asha R");
        assertThat(result.orders())
                .extracting(Order::orderId)
                .containsExactly("DB90003", "DB90002", "DB90001");
    }

    @ParameterizedTest(name = "\"{0}\" is read as 9876500011")
    @ValueSource(strings = {
            "+91 98765 00011",
            "+919876500011",
            "098765-00011",
            "91 98765 00011",
            " 98765 00011 ",
            "98765-00011"
    })
    @DisplayName("+91, spaces, dashes and a leading 0 are normalised away")
    void normalisesPhoneFormats(String typed) {
        SearchResult result = search.search(typed);

        assertThat(result.matchedBy()).isEqualTo(MatchedBy.PHONE);
        assertThat(result.customerPhone()).isEqualTo("9876500011");
        assertThat(result.orders()).hasSize(3);
    }

    @Test
    @DisplayName("an order ID resolves to the customer and returns all their orders")
    void resolvesOrderIdCaseInsensitively() {
        SearchResult result = search.search("db90002");

        assertThat(result.matchedBy()).isEqualTo(MatchedBy.ORDER_ID);
        assertThat(result.customerPhone()).isEqualTo("9876500011");
        assertThat(result.orders())
                .extracting(Order::orderId)
                .containsExactly("DB90003", "DB90002", "DB90001");
    }

    @Test
    @DisplayName("an AWB resolves to the customer and returns all their orders")
    void resolvesAwbCaseInsensitively() {
        SearchResult result = search.search("dl883355");

        assertThat(result.matchedBy()).isEqualTo(MatchedBy.AWB);
        assertThat(result.customerPhone()).isEqualTo("9876500022");
        assertThat(result.orders())
                .extracting(Order::orderId)
                .containsExactly("DB90004");
    }

    @Test
    @DisplayName("a well-formed key that matches nothing returns an empty result")
    void returnsNothingForUnknownKey() {
        SearchResult result = search.search("DB99999");

        assertThat(result.found()).isFalse();
        assertThat(result.matchedBy()).isEqualTo(MatchedBy.NONE);
        assertThat(result.orders()).isEmpty();
    }

    @Test
    @DisplayName("blank input is not a search")
    void returnsNothingForBlankQuery() {
        assertThat(search.search("   ").matchedBy()).isEqualTo(MatchedBy.NONE);
        assertThat(search.search(null).matchedBy()).isEqualTo(MatchedBy.NONE);
    }

    @Test
    @DisplayName("a number that cannot be an Indian mobile is rejected, not guessed")
    void rejectsNonMobileNumbers() {
        assertThat(search.search("12345").matchedBy()).isEqualTo(MatchedBy.NONE);
        assertThat(search.search("1234567890").matchedBy()).isEqualTo(MatchedBy.NONE);
        assertThat(search.search("98765000110").matchedBy()).isEqualTo(MatchedBy.NONE);
    }

    @Test
    void normalizePhoneReturnsEmptyForUnusableInput() {
        assertThat(SearchService.normalizePhone("")).isEmpty();
        assertThat(SearchService.normalizePhone("+91")).isEmpty();
        assertThat(SearchService.normalizePhone("abcdefghij")).isEmpty();
        assertThat(SearchService.normalizePhone("0123456789")).isEqualTo(Optional.empty());
    }
}
