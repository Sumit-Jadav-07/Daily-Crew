package com.dailybrew.ordertool.service;

import java.text.NumberFormat;
import java.util.Locale;

import org.springframework.stereotype.Service;

import com.dailybrew.ordertool.domain.Order;

/**
 * The suggested reply for an open ticket, keyed on the latest order's status.
 *
 * <p>Deterministic on purpose: no model call, so the same order always produces
 * the same draft, it costs nothing, and support can trust what they see. A late
 * shipment gets one extra apology paragraph rather than a different template, so
 * the rest of the message stays recognisable.
 *
 * <p>Nothing here states a delivery date. The CSV has no {@code delivered_at},
 * and {@code created_at} is the order date, not the day the parcel arrived — so
 * the delivered reply says "marked delivered" and lets support check the courier
 * page for the exact time.
 */
@Service
public class ReplyTemplates {

    private static final NumberFormat RUPEES =
            NumberFormat.getNumberInstance(Locale.forLanguageTag("en-IN"));

    static final String NO_ORDER =
            "I could not find an order for this phone number. Could you share the order ID "
                    + "or the AWB number so I can check it?";

    /**
     * @param late true when the order is shipped and past the delivery window;
     *             appends an apology and an escalation promise
     */
    public String suggest(Order order, boolean late) {
        String base = switch (order.status()) {
            case "packed" -> packed(order);
            case "shipped" -> shipped(order);
            case "delivered" -> delivered(order);
            case "returned" -> returned(order);
            // The schema CHECK makes this unreachable; a neutral sentence beats a 500.
            default -> "I am checking this order with the warehouse and will update you shortly.";
        };
        return late ? base + "\n\n" + apology(order) : base;
    }

    private static String packed(Order order) {
        return "Hi " + firstName(order) + ", order " + order.orderId()
                + " is packed and waiting for courier pickup. It goes out within 1-2 business"
                + " days, and you will get the AWB number by SMS as soon as it is handed over.";
    }

    private static String shipped(Order order) {
        String tracking = hasText(order.awb())
                ? "AWB " + order.awb() + "."
                : "The tracking number will follow by SMS.";
        return "Hi " + firstName(order) + ", order " + order.orderId()
                + " is on the way with " + courier(order) + ". " + tracking
                + " Delivery usually takes 3-7 business days.";
    }

    private static String delivered(Order order) {
        return "Hi " + firstName(order) + ", our records show order " + order.orderId()
                + " as delivered. If it has not reached you, reply within 48 hours and I will"
                + " raise a courier investigation.";
    }

    private static String returned(Order order) {
        return "Hi " + firstName(order) + ", order " + order.orderId()
                + " came back to us as a return. The refund of " + money(order.total())
                + " goes to the original payment method in 5-7 working days. Tell me if you"
                + " would rather have it reshipped.";
    }

    private static String apology(Order order) {
        return "Sorry about the wait - this is past our 3-7 day window, so I am raising a"
                + " priority check with " + courier(order) + " today and will update you"
                + " within 24 hours.";
    }

    /** "Asha R" -> "Asha". A missing name must not produce "Hi ,". */
    private static String firstName(Order order) {
        String name = order.customerName() == null ? "" : order.customerName().strip();
        if (name.isEmpty()) {
            return "there";
        }
        return name.split("\\s+")[0];
    }

    private static String courier(Order order) {
        return hasText(order.courier()) ? order.courier() : "our courier partner";
    }

    private static boolean hasText(String value) {
        return value != null && !value.isBlank();
    }

    private static String money(int total) {
        return "\u20B9" + RUPEES.format(total);
    }
}
