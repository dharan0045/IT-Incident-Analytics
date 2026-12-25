import pandas as pd

# Load raw dataset
df = pd.read_csv(
    "data/raw/incident_event_log.csv",
    na_values=["?"],
    low_memory=False
)

# Convert timestamp columns
date_columns = [
    "opened_at",
    "sys_created_at",
    "sys_updated_at",
    "resolved_at",
    "closed_at"
]

for col in date_columns:
    df[col] = pd.to_datetime(
        df[col],
        format="%d/%m/%Y %H:%M",
        errors="coerce"
    )

# Sort events chronologically
df = df.sort_values(
    ["number", "sys_updated_at", "sys_mod_count"],
    na_position="first"
)

# Extract final incident records
incidents = df.drop_duplicates(
    subset="number",
    keep="last"
).copy()

# Calculate resolution time in hours
incidents["resolution_hours"] = (
    incidents["resolved_at"] - incidents["opened_at"]
).dt.total_seconds() / 3600

# Calculate closure time in hours
incidents["closure_hours"] = (
    incidents["closed_at"] - incidents["opened_at"]
).dt.total_seconds() / 3600

# Validate processed data
print("\nIncident Dataset Shape")
print(incidents.shape)

print("\nResolution Time Statistics")
print(incidents["resolution_hours"].describe())

print("\nNegative Resolution Times")
print((incidents["resolution_hours"] < 0).sum())

print("\nMissing Resolution Times")
print(incidents["resolution_hours"].isna().sum())

print("\nResolution Hours by SLA")
print(incidents.groupby("made_sla")["resolution_hours"].describe())

print("\nMissing Timestamps")
print(df[date_columns].isna().sum()) 
# Missing resolution analysis
missing = incidents[incidents["resolved_at"].isna()]

print("\nMissing Resolution by SLA")
print(missing["made_sla"].value_counts())

print("\nMissing Resolution by Closure Code")
print(missing["closed_code"].value_counts(dropna=False))

# Check timestamp inconsistencies
print("\nResolved After Closure")
print((incidents["resolved_at"] >
       incidents["closed_at"]).sum())

print("\nNegative Closure Times")
print((incidents["closure_hours"] < 0).sum())

# Investigate extreme durations
print("\nResolution Percentiles")
print(incidents["resolution_hours"].quantile(
    [0.50, 0.75, 0.90, 0.95, 0.99]
))

print("\nZero Hour Resolutions")
print((incidents["resolution_hours"] == 0).sum())

# Priority-based analysis
print("\nResolution by Priority")
print(incidents.groupby("priority")["resolution_hours"]
      .agg(["count", "mean", "median", "max"]))
# Standardize unknown states
df["incident_state"] = df["incident_state"].replace(
    "-100", "Unknown"
)

# Provisional SLA breach indicator
incidents["sla_breach"] = (~incidents["made_sla"]).astype(int)

# Missing resolution flag
incidents["missing_resolution"] = (
    incidents["resolution_hours"].isna().astype(int)
)

# Zero resolution flag
incidents["zero_resolution"] = (
    incidents["resolution_hours"] == 0
).astype(int)

# Extreme resolution flag
p99 = incidents["resolution_hours"].quantile(0.99)

incidents["extreme_resolution"] = (
    incidents["resolution_hours"] > p99
).astype(int)

# Time features
incidents["opened_hour"] = incidents["opened_at"].dt.hour
incidents["opened_day"] = incidents["opened_at"].dt.day_name()
incidents["opened_month"] = incidents["opened_at"].dt.month

incidents["is_weekend"] = (
    incidents["opened_at"].dt.day_of_week >= 5
).astype(int)

# Total events per incident
incidents["event_count"] = incidents["number"].map(
    df["number"].value_counts()
)

# Validation
print("\nFinal Dataset Shape")
print(incidents.shape)

print("\nSLA Breach Rate")
print(round(incidents["sla_breach"].mean() * 100, 2))

print("\nFeature Summary")
print(incidents[[
    "missing_resolution",
    "zero_resolution",
    "extreme_resolution",
    "is_weekend"
]].sum())

# Export datasets
df.to_csv("data/processed/incident_events.csv", index=False)

incidents.to_csv(
    "data/processed/incidents.csv",
    index=False
)

print("\nDatasets exported successfully")