package com.example.tickets;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;

@SpringBootTest
@AutoConfigureMockMvc
class TicketShopTests {
    @Autowired
    MockMvc mvc;
    @Autowired
    JdbcTemplate jdbc;

    @BeforeEach
    void seed() {
        jdbc.execute("TRUNCATE bookings, events RESTART IDENTITY");
        jdbc.update("INSERT INTO events VALUES (1, 'Concert', 3)");
    }

    private ResultActions book(int quantity) throws Exception {
        return mvc.perform(post("/events/1/bookings").contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\":\"ada@example.com\",\"quantity\":" + quantity + "}"));
    }

    @Test
    void bookingTakesTicketsOutOfTheStock() throws Exception {
        book(2).andExpect(status().isCreated()).andExpect(jsonPath("$.quantity").value(2));
        mvc.perform(get("/events/1")).andExpect(jsonPath("$.remaining").value(1));
        mvc.perform(get("/bookings").param("email", "ada@example.com"))
                .andExpect(jsonPath("$.length()").value(1));
    }

    @Test
    void refusesMoreTicketsThanLeft() throws Exception {
        book(4).andExpect(status().isConflict());
        mvc.perform(get("/events/1")).andExpect(jsonPath("$.remaining").value(3));
    }

    @Test
    void refusesInvalidQuantity() throws Exception {
        book(0).andExpect(status().isBadRequest());
    }

    @Test
    void exportsBookingsAsCsv() throws Exception {
        book(1);
        mvc.perform(get("/events/1/bookings.csv")).andExpect(status().isOk())
                .andExpect(content().string("id,email,quantity\n1,ada@example.com,1\n"));
        mvc.perform(get("/events/99/bookings.csv")).andExpect(status().isNotFound());
    }
}
