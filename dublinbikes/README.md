# Dublin Bikes & Weather Analysis

A data pipeline that collects live Dublin Bikes station availability and central Dublin weather snapshots about every 3 minutes, cleans and transforms the raw daily CSVs in Python, engineers time-based features, stores the cleaned data in both local SQLite and cloud PostgreSQL (Supabase), and analyses usage patterns by hour, day type, station, and weather.

[GitHub Actions runs](https://github.com/jinurani90/pa_data/actions/workflows/collect_bikes.yml) · [Results CSV](results.csv) · [Derived Features CSV](features.csv) · [Latest Output](results_output.txt)

## Data sources and coverage

- **Dublin Bikes GBFS API:** live station availability (`num_bikes`, `num_docks_available`, `is_installed`, `is_renting`) across **113** active stations.
- **Open-Meteo Weather API:** central Dublin weather (`temperature`, `humidity`, `wind_speed`, `precipitation`, `weather_code`), plus a 15-minute historical backfill ([`weather_backfill_15min.csv`](data/weather/weather_backfill_15min.csv)) used to fill early missing weather readings.
- **Coverage:** the main analysis covers one full month (**15 November to 14 December 2026**, 30 daily CSV files, `1,461,426` raw rows → `1,194,939` clean rows). Live collection continues automatically into `data/bikes/csv/`.

## Pipeline workflow
1. **Collect.** An external scheduler on [cron-job.org](https://cron-job.org/) triggers the GitHub Actions workflow (`workflow_dispatch`) about every 3 minutes—used instead of GitHub's built-in scheduler for reliable 3-minute runs—to fetch live station status and central Dublin weather, appending each snapshot to a daily CSV (`data/bikes/csv/status_YYYY-MM-DD.csv`). [Workflow configuration](../.github/workflows/collect_bikes.yml) · [Collector script](collectors/bikes_collect.py)
  <img width="1440" height="833" alt="Screenshot 2026-12-18 at 8 37 22 PM" src="https://github.com/user-attachments/assets/d0f25daf-357f-4b20-8ac6-0d08d187657c" />

3. **Clean, transform, and engineer features.** Stacks all daily CSVs, parses UTC timestamps, checks duplicates (`0`), filters out overnight/out-of-service rows (`261,511` removed), fills missing weather by left-joining on 15-minute slots (`32,986` missing → `0`), computes station-level `bike_change`, real `minutes_since_last`, and `change_per_hour`, drops each station's first reading and gaps over 30 minutes, labels `change_type`, and writes `clean_data.csv` (generated locally, not tracked on GitHub). [Data analysis script](data_analysis.py)
4. **Analyse usage patterns.** Converts timestamps to `Europe/Dublin` local time, excludes possible van redistribution (`>= 5` bikes), and compares rider activity by hour, weekday vs. weekend, top 10 busiest stations, and rain vs. no rain. [Pattern script](pattern.py)
5. **Generate summary tables.** Computes final summary metrics and the derived features table, saving [`results.csv`](results.csv), [`features.csv`](features.csv), and [`results_output.txt`](results_output.txt). [Results script](results.py)
6. **Store in relational databases (Supabase PostgreSQL).** Loads `clean_data.csv` into three normalised tables (`stations`, `weather`, `readings`) with primary and foreign keys and in hosted PostgreSQL on Supabase verifies row counts, and runs a SQL `JOIN` between readings and weather to confirm SQL matches pandas. [Supabase PostgreSQL script](postgres_db.py)

## Transformations (what I did to the raw data)

1. Combined all 30 daily CSVs (status_*.csv) into one table (1,461,426 rows).
2. Converted collected_at text into real UTC date-times (pd.to_datetime(..., utc=True)).
3. Checked for duplicate rows on (station_id, collected_at) (0 found).
4. Kept only stations that are installed and renting (is_installed == 1 and is_renting == 1), removing `261,511` out-of-service/overnight rows (Dublin Bikes closes roughly 00:30–05:00).
5. Filled missing weather by rounding each reading down to a 15 minute slot_utc and left-joining [`weather_backfill_15min.csv`](data/weather/weather_backfill_15min.csv) (missing weather dropped from `32,986` to `0`).
6. Sorted each station's readings in time order (station_id, collected_at).
7. Compared each reading with that station's previous reading using `groupby("station_id").diff()`.
8. Dropped each station's first reading (`113`) and any gap over 30 minutes (`4,298` overnight/outage gaps), leaving `1,194,939` rows.
9. Converted times to `Europe/Dublin` local time in [`pattern.py`](pattern.py) and [`results.py`](results.py) to extract `hour`, `is_weekend`, `activity`, and `raining`.



  
## Database and new derived features
 
### Relational tables & [`postgres_db.py`](postgres_db.py)

The cleaned dataset is stored in three normalised tables  hosted PostgreSQL on Supabase (uploaded via `psycopg2` `COPY`, with `DATABASE_URL` kept in a gitignored `.env` file):

<img width="1437" height="858" alt="Screenshot 2026-12-18 at 8 18 19 PM" src="https://github.com/user-attachments/assets/56147aff-5f9b-4a08-9fe2-8965552cc183" />


| Table | Key | Rows | Purpose |
|---|---|---|---|
| `stations` | `station_id` (primary key) | `113` | One row per station. |
| `weather` | `slot_utc` (primary key) | `2,277` | One row per 15-minute weather slot. |
| `readings` | `reading_id` (primary key), foreign keys `station_id` and `slot_utc` | `1,194,939` | Each cleaned bike reading with its calculated change and category. |

Both scripts verify all row counts and run a SQL `JOIN` between `readings` and `weather` comparing rain vs. no rain (`3.22` vs. `3.66` bikes/hour in Postgres, matching pandas).


## New derived features

Full table in `features.csv`.

| Feature | How it's made | Example / summary |
|---|---|---|
| `slot_utc` | `collected_at` rounded down to 15 minutes, used to join weather | 2026-11-15 07:45 |
| `bike_change` | bikes now minus the station's previous reading | mean 0.0 |
| `minutes_since_last` | real minutes since the station's previous reading | median 3.0 min |
| `change_per_hour` | `bike_change / minutes_since_last * 60` | max 771.4 (see Limitations) |
| `change_type` | no change / increase / decrease / possible redistribution (5+ bikes) | 4 categories |
| `local_time` | `collected_at` converted to Dublin time | 2026-11-15 07:52 |
| `hour` | hour of day from `local_time` | busiest hour 8:00 |
| `is_weekend` | Saturday or Sunday | 29.7% of readings |
| `activity` | size of `change_per_hour` (ignores direction) | mean 3.59 bikes/hour |
| `raining` | precipitation above 0 | 16.3% of readings |

The rules behind these features are my own choices: gaps over 30 minutes
are dropped, a change of 5 or more bikes is marked as possible
redistribution, and overnight not-renting readings are removed. The code
that saves the features table was written with AI help.


## Early results (progress meeting, 27 November – first two weeks of data)

| Measure | Value |
|---|---|
| Rows after cleaning | 410,111 |
| Stations | 113 |
| Busiest hour (Dublin time) | 8:00 |
| Activity at busiest hour | 8.49 bikes/hour |
| Weekday activity at 08:00 | 10.68 bikes/hour |
| Weekend activity at 08:00 | 1.21 bikes/hour |
| Busiest station (ID) | 69 (2,130 bikes moved) |
| Activity when raining | 3.21 bikes/hour |
| Activity when not raining | 3.92 bikes/hour |
| Readings with no change | 83.0% |
| Possible redistribution | 0.3% |



**What this means**
- **Commuting:** at 8am, weekdays are about 9 times busier than weekends.
- **Rain:** activity is about 18% lower when it rains. This is a link seen
  over a short period, not proof that rain causes it.
- **Quiet most of the time:** 83% of 3-minute readings show no change, and
  only 0.3% look like van redistribution.


## Final results (one month of data, 15 November – 14 December)

| Measure | Value |
|---|---|
| Rows after cleaning | 1,194,939 |
| Stations | 113 |
| Busiest hour (Dublin time) | 8:00 |
| Activity at busiest hour | 7.3 bikes/hour |
| Weekday activity at 08:00 | 9.89 bikes/hour |
| Weekend activity at 08:00 | 1.27 bikes/hour |
| Busiest station (ID) | 69 (5,742 bikes moved) |
| Activity when raining | 3.23 bikes/hour |
| Activity when not raining | 3.66 bikes/hour |
| Readings with no change | 84.2% |
| Possible redistribution | 0.2% |

**What this means**
- **Commuting:** at 8am, weekdays are about 8 times busier than weekends.
- **Rain:** activity is about 12% lower when it rains. This is a link seen
  over a short period, not proof that rain causes it.
- **Quiet most of the time:** 84% of 3 minute readings show no change, and
  only 0.2% look like van redistribution.

  

## Limitations
- Only about one month of data (15 November to 14 December 2026).
- Readings less than a minute apart can make change per hour look very large (up to 771 bikes/hour); removing them barely changes the averages.
- The threshold of 5 bikes for redistribution is a guess, not confirmed by
  the operator.
- The weather is for central Dublin, not for each station.
- The 30-minute gap cut-off is a choice I made.

 ## My work and AI help

- **My work:** I chose the project questions, the cleaning and feature rules (overnight not renting removal, 30minute gap cut-off, 5bike redistribution threshold), ran the pipeline step by step, and checked all outputs and SQL database counts against pandas.
- **AI help:** I used AI tools for pandas and SQL syntax suggestions, the collector setup, and the code that formats the summary tables. I also included annotations in every file to indicate where AI assistance was used.

