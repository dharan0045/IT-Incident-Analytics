import pandas as pd
from sqlalchemy import text
from database import engine

# Timestamp columns
date_columns = [
    "opened_at",
    "sys_created_at",
    "sys_updated_at",
    "resolved_at",
    "closed_at"
]

# Load processed datasets
incidents = pd.read_csv(
    "data/processed/incidents.csv",
    parse_dates=date_columns,
    low_memory=False
)

events = pd.read_csv(
    "data/processed/incident_events.csv",
    parse_dates=date_columns,
    low_memory=False
)

# Database transaction
with engine.begin() as connection:

    print("Loading incidents...")

    incidents.to_sql(
        "incidents",
        connection,
        schema="analytics",
        if_exists="fail",
        index=False,
        chunksize=5000
    )

    print("Loading incident events...")

    events.to_sql(
        "incident_events",
        connection,
        schema="analytics",
        if_exists="fail",
        index=False,
        chunksize=5000
    )

    # Primary key
    connection.execute(text("""
        ALTER TABLE analytics.incidents
        ADD PRIMARY KEY (number)
    """))

    # Event primary key
    connection.execute(text("""
        ALTER TABLE analytics.incident_events
        ADD COLUMN event_id BIGINT
        GENERATED ALWAYS AS IDENTITY PRIMARY KEY
    """))

    # Foreign key
    connection.execute(text("""
        ALTER TABLE analytics.incident_events
        ADD CONSTRAINT fk_incident
        FOREIGN KEY (number)
        REFERENCES analytics.incidents(number)
    """))

    # Index for faster ticket history lookups
    connection.execute(text("""
        CREATE INDEX idx_event_number
        ON analytics.incident_events(number)
    """))

print("Data loaded successfully!")