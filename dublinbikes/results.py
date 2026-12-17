import os
import pandas as pd

# 1. Load the clean data
folder = os.path.dirname(os.path.abspath(__file__))
df = pd.read_csv(os.path.join(folder, "clean_data.csv"), dtype={"station_id": str})
df["collected_at"] = pd.to_datetime(df["collected_at"], utc=True)

# 2. Add Dublin hour and weekend columns
df["local_time"] = df["collected_at"].dt.tz_convert("Europe/Dublin")
df["hour"] = df["local_time"].dt.hour
df["is_weekend"] = df["local_time"].dt.dayofweek >= 5

# 3. Keep rider movements only (no possible van moves)
riders = df[df["change_type"] != "possible redistribution"].copy()
riders["activity"] = riders["change_per_hour"].abs()
riders["bikes_moved"] = riders["bike_change"].abs()

# 4. Busiest hour
hourly = riders.groupby("hour")["activity"].mean()
busiest_hour = hourly.idxmax()
busiest_hour_value = round(hourly.max(), 2)

# 5. Weekday vs weekend at 8am
weekday_8 = riders[(riders["is_weekend"] == False) & (riders["hour"] == 8)]
weekend_8 = riders[(riders["is_weekend"] == True) & (riders["hour"] == 8)]
weekday_8_value = round(weekday_8["activity"].mean(), 2)
weekend_8_value = round(weekend_8["activity"].mean(), 2)

# 6. Busiest station
station_totals = riders.groupby("station_id")["bikes_moved"].sum()
busiest_station = station_totals.idxmax()
busiest_station_value = int(station_totals.max())

# 7. Rain vs no rain
rain_rows = riders[riders["precipitation"] > 0]
dry_rows = riders[riders["precipitation"] == 0]
rain_value = round(rain_rows["activity"].mean(), 2)
dry_value = round(dry_rows["activity"].mean(), 2)

# 8. Change type shares
total = len(df)
no_change_pct = round(len(df[df["change_type"] == "no change"]) / total * 100, 1)
redistribution_pct = round(len(df[df["change_type"] == "possible redistribution"]) / total * 100, 1)

# 9. Put it all in a table
results = pd.DataFrame({
    "Measure": [
        "Rows after cleaning",
        "Stations",
        "Busiest hour (Dublin time)",
        "Activity at busiest hour (bikes/hour)",
        "Weekday activity at 08:00 (bikes/hour)",
        "Weekend activity at 08:00 (bikes/hour)",
        "Busiest station (ID)",
        "Bikes moved at busiest station",
        "Activity when raining (bikes/hour)",
        "Activity when not raining (bikes/hour)",
        "Readings with no change (%)",
        "Possible redistribution (%)",
    ],
    "Value": [
        total,
        df["station_id"].nunique(),
        str(busiest_hour) + ":00",
        busiest_hour_value,
        weekday_8_value,
        weekend_8_value,
        busiest_station,
        busiest_station_value,
        rain_value,
        dry_value,
        no_change_pct,
        redistribution_pct,
    ],
})

print(results.to_string(index=False))
results.to_csv(os.path.join(folder, "results.csv"), index=False)
print("Saved results.csv")

# ##########################################################
# Features table: code written with AI help .
# My part: the features come from my cleaning pipeline
# (data_analysis.py), and I chose the rules behind them:
# drop gaps > 30 min, >= 5 bikes = possible redistribution,
# remove overnight not-renting readings.
# ##########################################################

# ---------- DERIVED FEATURES TABLE ----------
print("\nNew derived features (the new columns I created):")
features = pd.DataFrame({
    "Feature": [
        "slot_utc", "bike_change", "minutes_since_last", "change_per_hour",
        "change_type", "local_time", "hour", "is_weekend", "activity", "raining",
    ],
    "How it's made": [
        "collected_at rounded down to 15 min",
        "num_bikes minus station's previous reading",
        "real minutes since station's previous reading",
        "bike_change / minutes_since_last * 60",
        "no change / increase / decrease / possible redistribution (5+ bikes)",
        "collected_at converted to Europe/Dublin",
        "hour of day from local_time",
        "Saturday or Sunday",
        "abs(change_per_hour)",
        "precipitation > 0",
    ],
    "Example / summary": [
        df["slot_utc"].iloc[0],
        "mean " + str(round(df["bike_change"].mean(), 3)),
        "median " + str(round(df["minutes_since_last"].median(), 2)) + " min",
        "max " + str(round(df["change_per_hour"].abs().max(), 1)) + " bikes/hour",
        str(df["change_type"].nunique()) + " categories",
        str(df["local_time"].iloc[0]),
        "busiest hour " + str(busiest_hour) + ":00",
        str(round(df["is_weekend"].mean() * 100, 1)) + "% of readings at weekend",
        "mean " + str(round(riders["activity"].mean(), 2)) + " bikes/hour",
        str(round((df["precipitation"] > 0).mean() * 100, 1)) + "% of readings in rain",
    ],
})

print(features.to_string(index=False))
features.to_csv(os.path.join(folder, "features.csv"), index=False)
print("Saved features.csv")