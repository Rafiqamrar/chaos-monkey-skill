package com.example.tickets;

import java.io.IOException;
import java.io.Writer;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.List;
import java.util.Optional;
import javax.sql.DataSource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

@Repository
public class TicketRepository {
    private static final RowMapper<Event> EVENT = (rs, row) ->
            new Event(rs.getLong("id"), rs.getString("name"), rs.getInt("remaining"));
    private static final RowMapper<Booking> BOOKING = (rs, row) ->
            new Booking(rs.getLong("id"), rs.getLong("event_id"), rs.getString("email"), rs.getInt("quantity"));

    private final JdbcTemplate jdbc;
    private final DataSource dataSource;

    public TicketRepository(JdbcTemplate jdbc, DataSource dataSource) {
        this.jdbc = jdbc;
        this.dataSource = dataSource;
    }

    public Optional<Event> findEvent(long id) {
        return jdbc.query("SELECT id, name, remaining FROM events WHERE id = ?", EVENT, id).stream().findFirst();
    }

    /** Takes tickets out of the stock. Returns false when there are not enough left. */
    public boolean takeTickets(long eventId, int quantity) {
        return jdbc.update("UPDATE events SET remaining = remaining - ? WHERE id = ? AND remaining >= ?",
                quantity, eventId, quantity) == 1;
    }

    public Booking addBooking(long eventId, String email, int quantity) {
        return jdbc.queryForObject(
                "INSERT INTO bookings (event_id, email, quantity) VALUES (?, ?, ?) "
                        + "RETURNING id, event_id, email, quantity",
                BOOKING, eventId, email, quantity);
    }

    public List<Booking> findBookingsByEmail(String email) {
        return jdbc.query("SELECT id, event_id, email, quantity FROM bookings WHERE email = ? ORDER BY id",
                BOOKING, email);
    }

    /** Streams the bookings of an event as CSV, without loading them all in memory. */
    public void exportBookings(long eventId, Writer out) throws SQLException, IOException {
        try (Connection connection = dataSource.getConnection();
             PreparedStatement statement = connection.prepareStatement(
                     "SELECT id, email, quantity FROM bookings WHERE event_id = ? ORDER BY id")) {
            statement.setLong(1, eventId);
            try (ResultSet rows = statement.executeQuery()) {
                if (!rows.next()) {
                    throw new NotFoundException("No bookings for event " + eventId);
                }
                out.write("id,email,quantity\n");
                do {
                    out.write(rows.getLong(1) + "," + rows.getString(2) + "," + rows.getInt(3) + "\n");
                } while (rows.next());
            }
        }
    }
}
