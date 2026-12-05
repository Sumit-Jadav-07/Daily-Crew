package com.dailybrew.ordertool.seed;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Loads {@code orders.csv} and {@code tickets.csv} into SQLite on boot.
 *
 * <p>Re-seeds by default so the database can never silently disagree with the
 * CSVs: a stale database would make a correct query look wrong. The whole
 * reload runs in one transaction, so a bad CSV leaves the previous data intact.
 */
@Component
public class CsvSeeder implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(CsvSeeder.class);

    private static final String INSERT_ORDER =
            "INSERT INTO orders (order_id, customer_phone, customer_name, created_at, "
                    + "status, courier, awb, pincode, items, total) VALUES (?,?,?,?,?,?,?,?,?,?)";

    private static final String INSERT_TICKET =
            "INSERT INTO tickets (ticket_id, customer_phone, created_at, channel, message, status)"
                    + " VALUES (?,?,?,?,?,?)";

    private final JdbcTemplate jdbc;
    private final TransactionTemplate transaction;
    private final Path dataDir;
    private final boolean reload;

    public CsvSeeder(
            JdbcTemplate jdbc,
            TransactionTemplate transaction,
            @Value("${dailybrew.data-dir:data}") String dataDir,
            @Value("${dailybrew.seed.reload:true}") boolean reload
    ) {
        this.jdbc = jdbc;
        this.transaction = transaction;
        this.dataDir = Path.of(dataDir).toAbsolutePath().normalize();
        this.reload = reload;
    }

    @Override
    public void run(ApplicationArguments args) throws IOException {
        Path ordersCsv = dataDir.resolve("orders.csv");
        Path ticketsCsv = dataDir.resolve("tickets.csv");

        if (!Files.isReadable(ordersCsv) || !Files.isReadable(ticketsCsv)) {
            throw new IllegalStateException(
                    "Missing " + ordersCsv + " or " + ticketsCsv
                            + ". Run `python seed.py` in part-c-order-tool/ first.");
        }

        if (!reload) {
            Long existing = jdbc.queryForObject("SELECT COUNT(*) FROM orders", Long.class);
            if (existing != null && existing > 0) {
                log.info("orders table already has {} rows, skipping seed", existing);
                return;
            }
        }

        List<Object[]> orders = readOrders(ordersCsv);
        List<Object[]> tickets = readTickets(ticketsCsv);

        transaction.executeWithoutResult(status -> {
            jdbc.update("DELETE FROM orders");
            jdbc.update("DELETE FROM tickets");
            jdbc.batchUpdate(INSERT_ORDER, orders);
            jdbc.batchUpdate(INSERT_TICKET, tickets);
        });

        log.info("seeded {} orders and {} tickets from {}", orders.size(), tickets.size(), dataDir);
    }

    private List<Object[]> readOrders(Path path) throws IOException {
        List<List<String>> rows = Csv.readAll(path);
        Map<String, Integer> header = headerIndex(rows, path);
        List<Object[]> values = new ArrayList<>(Math.max(0, rows.size() - 1));

        for (int i = 1; i < rows.size(); i++) {
            List<String> row = rows.get(i);
            int line = i + 1;
            values.add(new Object[]{
                    text(row, header, "order_id", path, line),
                    text(row, header, "customer_phone", path, line),
                    text(row, header, "customer_name", path, line),
                    text(row, header, "created_at", path, line),
                    text(row, header, "status", path, line),
                    // A packed order has no courier and no AWB. The CSV writes
                    // those as empty strings; storing "" instead of NULL would
                    // break the CHECK constraint and put a blank AWB in the UI.
                    nullIfBlank(text(row, header, "courier", path, line)),
                    nullIfBlank(text(row, header, "awb", path, line)),
                    text(row, header, "pincode", path, line),
                    text(row, header, "items", path, line),
                    number(row, header, "total", path, line)
            });
        }
        return values;
    }

    private List<Object[]> readTickets(Path path) throws IOException {
        List<List<String>> rows = Csv.readAll(path);
        Map<String, Integer> header = headerIndex(rows, path);
        List<Object[]> values = new ArrayList<>(Math.max(0, rows.size() - 1));

        for (int i = 1; i < rows.size(); i++) {
            List<String> row = rows.get(i);
            int line = i + 1;
            values.add(new Object[]{
                    text(row, header, "ticket_id", path, line),
                    text(row, header, "customer_phone", path, line),
                    text(row, header, "created_at", path, line),
                    text(row, header, "channel", path, line),
                    text(row, header, "message", path, line),
                    text(row, header, "status", path, line)
            });
        }
        return values;
    }

    /** Map by column name so reordering a CSV cannot silently shift values. */
    private static Map<String, Integer> headerIndex(List<List<String>> rows, Path path) {
        if (rows.isEmpty()) {
            throw new IllegalStateException(path.getFileName() + " is empty");
        }
        Map<String, Integer> index = new HashMap<>();
        List<String> header = rows.get(0);
        for (int i = 0; i < header.size(); i++) {
            index.put(header.get(i).strip().toLowerCase(Locale.ROOT), i);
        }
        return index;
    }

    private static String text(
            List<String> row, Map<String, Integer> header, String column, Path path, int line
    ) {
        Integer index = header.get(column);
        if (index == null) {
            throw new IllegalStateException(
                    path.getFileName() + " has no `" + column + "` column");
        }
        if (index >= row.size()) {
            throw new IllegalStateException(
                    path.getFileName() + " line " + line + " is missing `" + column + "`");
        }
        return row.get(index).strip();
    }

    private static int number(
            List<String> row, Map<String, Integer> header, String column, Path path, int line
    ) {
        String value = text(row, header, column, path, line);
        try {
            return Integer.parseInt(value);
        } catch (NumberFormatException cause) {
            throw new IllegalStateException(
                    path.getFileName() + " line " + line + ": `" + column + "` is not a number: "
                            + value,
                    cause);
        }
    }

    private static String nullIfBlank(String value) {
        return value == null || value.isBlank() ? null : value;
    }
}
