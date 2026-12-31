package com.example.tickets;

public record Booking(long id, long eventId, String email, int quantity) {
}
