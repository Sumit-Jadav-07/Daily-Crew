package com.dailybrew.ordertool.domain;

import java.time.LocalDateTime;

/**
 * One row of {@code data/orders.csv}. Field names match the CSV columns so a
 * reader can check the mapping by eye.
 */
public record Order(
        String orderId,
        String customerPhone,
        String customerName,
        LocalDateTime createdAt,
        String status,
        String courier,
        String awb,
        String pincode,
        String items,
        int total
) {
}
