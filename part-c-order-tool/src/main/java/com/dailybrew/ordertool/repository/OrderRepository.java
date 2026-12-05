package com.dailybrew.ordertool.repository;

import java.time.LocalDateTime;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

import com.dailybrew.ordertool.domain.Order;
import com.dailybrew.ordertool.domain.Timestamps;

@Repository
public class OrderRepository {

    private static final String COLUMNS =
            "SELECT order_id, customer_phone, customer_name, created_at, status, "
                    + "courier, awb, pincode, items, total FROM orders";

    private static final RowMapper<Order> MAPPER = (rs, rowNum) -> new Order(
            rs.getString("order_id"),
            rs.getString("customer_phone"),
            rs.getString("customer_name"),
            Timestamps.parse(rs.getString("created_at")),
            rs.getString("status"),
            rs.getString("courier"),
            rs.getString("awb"),
            rs.getString("pincode"),
            rs.getString("items"),
            rs.getInt("total")
    );

    private final JdbcTemplate jdbc;

    public OrderRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /** All orders for one customer, newest first. Served by idx_orders_phone_created. */
    public List<Order> findByPhone(String phone) {
        return jdbc.query(
                COLUMNS + " WHERE customer_phone = ? ORDER BY created_at DESC, order_id DESC",
                MAPPER,
                phone
        );
    }

    /** COLLATE NOCASE so support can type db10231. Served by idx_orders_id_nocase. */
    public Optional<Order> findByIdIgnoreCase(String orderId) {
        return jdbc.query(
                COLUMNS + " WHERE order_id = ? COLLATE NOCASE",
                MAPPER,
                orderId
        ).stream().findFirst();
    }

    /** COLLATE NOCASE so support can type dl883201. Served by idx_orders_awb_nocase. */
    public Optional<Order> findByAwbIgnoreCase(String awb) {
        return jdbc.query(
                COLUMNS + " WHERE awb = ? COLLATE NOCASE",
                MAPPER,
                awb
        ).stream().findFirst();
    }

    public Optional<Order> findLatestByPhone(String phone) {
        return jdbc.query(
                COLUMNS + " WHERE customer_phone = ? ORDER BY created_at DESC, order_id DESC LIMIT 1",
                MAPPER,
                phone
        ).stream().findFirst();
    }

    /**
     * The newest order for each of the given phones, keyed by phone.
     *
     * <p>One query instead of one per phone: the open-ticket queue would otherwise
     * run a query per ticket. Ordering by created_at DESC and keeping the first
     * hit per phone gives the latest without a second pass.
     */
    public Map<String, Order> findLatestByPhones(Collection<String> phones) {
        if (phones == null || phones.isEmpty()) {
            return Map.of();
        }
        String placeholders = String.join(",", Collections.nCopies(phones.size(), "?"));
        List<Order> rows = jdbc.query(
                COLUMNS + " WHERE customer_phone IN (" + placeholders + ")"
                        + " ORDER BY created_at DESC, order_id DESC",
                MAPPER,
                phones.toArray()
        );
        Map<String, Order> latest = new LinkedHashMap<>();
        for (Order order : rows) {
            latest.putIfAbsent(order.customerPhone(), order);
        }
        return latest;
    }

    /**
     * Orders still in "shipped" that were created before the cutoff.
     *
     * <p>Not-delivered is implied by the status, so there is no second condition
     * to get wrong.
     */
    public List<Order> findShippedBefore(LocalDateTime cutoff) {
        return jdbc.query(
                COLUMNS + " WHERE status = 'shipped' AND created_at < ?"
                        + " ORDER BY created_at ASC, order_id ASC",
                MAPPER,
                Timestamps.format(cutoff)
        );
    }
}
