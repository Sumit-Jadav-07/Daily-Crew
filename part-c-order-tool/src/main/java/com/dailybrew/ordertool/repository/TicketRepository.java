package com.dailybrew.ordertool.repository;

import java.util.List;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

import com.dailybrew.ordertool.domain.PhoneTicketCount;
import com.dailybrew.ordertool.domain.Ticket;
import com.dailybrew.ordertool.domain.Timestamps;

@Repository
public class TicketRepository {

    private static final String COLUMNS =
            "SELECT ticket_id, customer_phone, created_at, channel, message, status FROM tickets";

    private static final RowMapper<Ticket> MAPPER = (rs, rowNum) -> new Ticket(
            rs.getString("ticket_id"),
            rs.getString("customer_phone"),
            Timestamps.parse(rs.getString("created_at")),
            rs.getString("channel"),
            rs.getString("message"),
            rs.getString("status")
    );

    private final JdbcTemplate jdbc;

    public TicketRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /** Oldest open ticket first: the queue is worked front to back. */
    public List<Ticket> findOpen() {
        return jdbc.query(
                COLUMNS + " WHERE status = 'open' ORDER BY created_at ASC, ticket_id ASC",
                MAPPER
        );
    }

    /**
     * Phones with more than one open ticket.
     *
     * <p>HAVING COUNT(*) > 1 is the flag itself, so the rule lives in one place
     * instead of being re-derived by the caller.
     */
    public List<PhoneTicketCount> findPhonesWithMultipleOpenTickets() {
        return jdbc.query(
                "SELECT customer_phone, COUNT(*) AS open_tickets FROM tickets"
                        + " WHERE status = 'open'"
                        + " GROUP BY customer_phone"
                        + " HAVING COUNT(*) > 1"
                        + " ORDER BY open_tickets DESC, customer_phone ASC",
                (rs, rowNum) -> new PhoneTicketCount(
                        rs.getString("customer_phone"),
                        rs.getInt("open_tickets")
                )
        );
    }
}
