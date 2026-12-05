package com.dailybrew.ordertool.domain;

import java.util.List;

/**
 * What the search box found.
 *
 * <p>{@code matchedBy} is returned so the UI can say "matched by AWB" instead of
 * leaving support guessing which key the query was interpreted as.
 */
public record SearchResult(
        MatchedBy matchedBy,
        String query,
        String customerPhone,
        String customerName,
        List<Order> orders
) {

    public enum MatchedBy {
        ORDER_ID,
        AWB,
        PHONE,
        NONE
    }

    public static SearchResult none(String query) {
        return new SearchResult(MatchedBy.NONE, query, null, null, List.of());
    }

    public boolean found() {
        return matchedBy != MatchedBy.NONE;
    }
}
