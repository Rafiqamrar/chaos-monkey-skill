package com.example.tickets;

import java.io.IOException;
import java.io.StringWriter;
import java.sql.SQLException;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class TicketController {
    private final BookingService service;
    private final TicketRepository tickets;

    public TicketController(BookingService service, TicketRepository tickets) {
        this.service = service;
        this.tickets = tickets;
    }

    @GetMapping("/events/{id}")
    public Event event(@PathVariable("id") long id) {
        return service.event(id);
    }

    @PostMapping("/events/{id}/bookings")
    @ResponseStatus(HttpStatus.CREATED)
    public Booking book(@PathVariable("id") long id, @RequestBody BookingRequest request) {
        return service.book(id, request);
    }

    @GetMapping("/bookings")
    public List<Booking> bookings(@RequestParam("email") String email) {
        return service.bookingsOf(email);
    }

    @GetMapping("/events/{id}/bookings.csv")
    public ResponseEntity<String> export(@PathVariable("id") long id) throws SQLException, IOException {
        StringWriter out = new StringWriter();
        tickets.exportBookings(id, out);
        return ResponseEntity.ok().header("Content-Type", "text/csv").body(out.toString());
    }

    @ExceptionHandler(IllegalArgumentException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public String badRequest(IllegalArgumentException error) {
        return error.getMessage();
    }
}
