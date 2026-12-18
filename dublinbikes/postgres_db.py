# ------------------------------------------------------------
# postgres_db.py: store clean_data.csv in Supabase PostgreSQL (3 linked tables)
# My work: I set up the Supabase database, chose the 3-table design matching
# database.py, ran the upload, and verified the row counts and SQL results.
# AI-assisted: psycopg2 connection, dotenv loading, and fast COPY upload syntax.
# ------------------------------------------------------------
import io
import os
import pandas as pd
import psycopg2
from dotenv import load_dotenv

folder = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(folder, "..", ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise SystemExit("DATABASE_URL not found in .env")

print("Reading clean_data.csv...")
df = pd.read_csv(os.path.join(folder, "clean_data.csv"), dtype={"station_id": str})

# Keep integer columns clean for PostgreSQL COPY
for col in ["num_bikes", "num_docks_available", "weather_code"]:
    df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")

conn = psycopg2.connect(DATABASE_URL)
cur = conn.cursor()

# 1. Create the 3 linked tables
cur.execute("""
DROP TABLE IF EXISTS readings;
DROP TABLE IF EXISTS stations;
DROP TABLE IF EXISTS weather;

CREATE TABLE stations (
    station_id TEXT PRIMARY KEY
);

CREATE TABLE weather (
    slot_utc TIMESTAMPTZ PRIMARY KEY,
    temperature DOUBLE PRECISION,
    humidity DOUBLE PRECISION,
    wind_speed DOUBLE PRECISION,
    precipitation DOUBLE PRECISION,
    weather_code INTEGER
);

CREATE TABLE readings (
    reading_id SERIAL PRIMARY KEY,
    station_id TEXT REFERENCES stations(station_id),
    collected_at TIMESTAMPTZ,
    slot_utc TIMESTAMPTZ REFERENCES weather(slot_utc),
    num_bikes INTEGER,
    num_docks_available INTEGER,
    bike_change DOUBLE PRECISION,
    minutes_since_last DOUBLE PRECISION,
    change_per_hour DOUBLE PRECISION,
    change_type TEXT
);
""")
conn.commit()
print("Tables created.")

# Helper: fast bulk upload using PostgreSQL COPY.  
def copy_df(cursor, frame, table, cols):
    buf = io.StringIO()
    frame[cols].to_csv(buf, index=False, header=False)
    buf.seek(0)
    cursor.copy_expert(
        f"COPY {table} ({', '.join(cols)}) FROM STDIN WITH (FORMAT csv)", buf
    )

# 2. Upload stations and weather
stations = df[["station_id"]].drop_duplicates()
copy_df(cur, stations, "stations", ["station_id"])

weather_cols = ["slot_utc", "temperature", "humidity", "wind_speed", "precipitation", "weather_code"]
weather = df[weather_cols].drop_duplicates(subset=["slot_utc"])
copy_df(cur, weather, "weather", weather_cols)
conn.commit()
print(f"Uploaded stations ({len(stations)}) and weather ({len(weather)}).")

# 3. Upload readings in chunks so we can see progress
reading_cols = [
    "station_id", "collected_at", "slot_utc", "num_bikes", "num_docks_available",
    "bike_change", "minutes_since_last", "change_per_hour", "change_type"
]
chunk_size = 200000
for start in range(0, len(df), chunk_size):
    chunk = df.iloc[start:start + chunk_size]
    copy_df(cur, chunk, "readings", reading_cols)
    conn.commit()
    print(f"Uploaded {min(start + chunk_size, len(df)):,} / {len(df):,} readings...")

# 4. Verify row counts and run example JOIN query
for table in ["stations", "weather", "readings"]:
    cur.execute(f"SELECT COUNT(*) FROM {table}")
    print(table, "rows in Postgres:", cur.fetchone()[0])

cur.execute("""
    SELECT CASE WHEN w.precipitation > 0 THEN 'rain' ELSE 'no rain' END AS weather,
           ROUND(AVG(ABS(r.change_per_hour))::numeric, 2) AS avg_activity
    FROM readings r
    JOIN weather w ON r.slot_utc = w.slot_utc
    WHERE r.change_type != 'possible redistribution'
    GROUP BY weather
""")
print("\nRain vs no rain (SQL JOIN in Postgres):", cur.fetchall())

cur.close()
conn.close()
print("Done!")


# Used the psycopg2 documentation for the connection and COPY syntax, and checked and verified the code with AI help.