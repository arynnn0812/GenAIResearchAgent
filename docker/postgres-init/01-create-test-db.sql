-- Runs only the first time the Postgres volume is created.
-- A separate database for automated tests, so tests can create and drop
-- tables freely without touching development data.
CREATE DATABASE research_agent_test;
