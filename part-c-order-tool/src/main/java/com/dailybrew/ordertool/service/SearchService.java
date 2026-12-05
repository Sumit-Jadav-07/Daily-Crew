package com.dailybrew.ordertool.service;

import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.regex.Pattern;

import org.springframework.stereotype.Service;

import com.dailybrew.ordertool.domain.Order;
import com.dailybrew.ordertool.domain.SearchResult;
import com.dailybrew.ordertool.domain.SearchResult.MatchedBy;
import com.dailybrew.ordertool.repository.OrderRepository;

/**
 * Resolves one search box to a customer, then returns all of that customer's
 * orders newest first.
 *
 * <p>Support pastes whatever the customer sent them: {@code +91 98765 00011},
 * {@code 098765-00011}, {@code db10231}, {@code dl883201}. Normalising here
 * keeps the repository queries exact, which is what lets them use an index.
 */
@Service
public class SearchService {

    private static final Pattern ORDER_ID = Pattern.compile("^DB\\d{5,}$");
    private static final Pattern AWB = Pattern.compile("^[A-Z]{2}\\d{6}$");
    private static final Pattern NON_DIGIT = Pattern.compile("[^0-9]");

    private final OrderRepository orders;

    public SearchService(OrderRepository orders) {
        this.orders = orders;
    }

    public SearchResult search(String rawQuery) {
        String query = rawQuery == null ? "" : rawQuery.strip();
        if (query.isEmpty()) {
            return SearchResult.none(query);
        }

        String upper = query.toUpperCase(Locale.ROOT);
        if (ORDER_ID.matcher(upper).matches()) {
            return orders.findByIdIgnoreCase(upper)
                    .map(order -> forCustomer(MatchedBy.ORDER_ID, query, order))
                    .orElseGet(() -> SearchResult.none(query));
        }
        if (AWB.matcher(upper).matches()) {
            return orders.findByAwbIgnoreCase(upper)
                    .map(order -> forCustomer(MatchedBy.AWB, query, order))
                    .orElseGet(() -> SearchResult.none(query));
        }
        return normalizePhone(query)
                .map(phone -> byPhone(query, phone))
                .orElseGet(() -> SearchResult.none(query));
    }

    /**
     * Reduce a typed phone number to the 10 digits stored in the database.
     *
     * <p>Handles {@code +91 98765 00011}, {@code 098765-00011} and
     * {@code 91 98765 00011}. Returns empty for anything that cannot be an
     * Indian mobile number, so a typo does not silently match someone else.
     */
    static Optional<String> normalizePhone(String raw) {
        String digits = NON_DIGIT.matcher(raw).replaceAll("");
        if (digits.length() == 12 && digits.startsWith("91")) {
            digits = digits.substring(2);
        } else if (digits.length() == 11 && digits.startsWith("0")) {
            digits = digits.substring(1);
        }
        if (digits.length() != 10) {
            return Optional.empty();
        }
        char first = digits.charAt(0);
        if (first < '6' || first > '9') {
            return Optional.empty();
        }
        return Optional.of(digits);
    }

    private SearchResult byPhone(String query, String phone) {
        List<Order> list = orders.findByPhone(phone);
        if (list.isEmpty()) {
            return SearchResult.none(query);
        }
        return new SearchResult(MatchedBy.PHONE, query, phone, list.get(0).customerName(), list);
    }

    /** An order ID or AWB is only the way in; the answer is the whole customer history. */
    private SearchResult forCustomer(MatchedBy matchedBy, String query, Order anchor) {
        List<Order> list = orders.findByPhone(anchor.customerPhone());
        String name = list.isEmpty() ? anchor.customerName() : list.get(0).customerName();
        return new SearchResult(matchedBy, query, anchor.customerPhone(), name, list);
    }
}
