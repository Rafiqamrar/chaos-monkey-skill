CREATE TABLE IF NOT EXISTS events (
    id        BIGINT PRIMARY KEY,
    name      TEXT NOT NULL,
    remaining INT  NOT NULL
);

CREATE TABLE IF NOT EXISTS bookings (
    id       BIGSERIAL PRIMARY KEY,
    event_id BIGINT NOT NULL REFERENCES events (id),
    email    TEXT   NOT NULL,
    quantity INT    NOT NULL CHECK (quantity > 0)
);

CREATE INDEX IF NOT EXISTS bookings_email_idx ON bookings (email);
CREATE INDEX IF NOT EXISTS bookings_event_idx ON bookings (event_id);
