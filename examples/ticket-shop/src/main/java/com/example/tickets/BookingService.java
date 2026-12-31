package com.example.tickets;

import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class BookingService {
    private final TicketRepository tickets;

    public BookingService(TicketRepository tickets) {
        this.tickets = tickets;
    }

    public Event event(long id) {
        return tickets.findEvent(id).orElseThrow(() -> new NotFoundException("No event " + id));
    }

    @Transactional
    public Booking book(long eventId, BookingRequest request) {
        if (request.quantity() < 1) {
            throw new IllegalArgumentException("quantity must be at least 1");
        }
        event(eventId);
        if (!tickets.takeTickets(eventId, request.quantity())) {
            throw new SoldOutException("Not enough tickets left for event " + eventId);
        }
        return tickets.addBooking(eventId, request.email(), request.quantity());
    }

    public List<Booking> bookingsOf(String email) {
        return tickets.findBookingsByEmail(email);
    }
}
