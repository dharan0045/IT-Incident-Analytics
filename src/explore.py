import pandas as pd

# Load dataset
df = pd.read_csv(
    "data/raw/incident_event_log.csv",
    na_values=["?"],
    low_memory=False
)

# Dataset dimensions
print("\nDataset Shape")
print(df.shape)

# Column names and data types
print("\nDataset Information")
df.info()

# Missing values
print("\nMissing Values")
print(df.isnull().sum())

# Duplicate rows
print("\nDuplicate Rows")
print(df.duplicated().sum())

# Unique incidents
print("\nUnique Incidents")
print(df["number"].nunique())

# Incident states
print("\nIncident States")
print(df["incident_state"].value_counts())

# SLA distribution
print("\nSLA Distribution")
print(df["made_sla"].value_counts())
# Events per incident
print("\nEvents per incident")
print(df.groupby("number").size().describe())

# Examine one complete incident
ticket = df["number"].iloc[0]

print("\nSample Incident Lifecycle")
print(df.loc[df["number"] == ticket, [
    "number",
    "incident_state",
    "sys_updated_at",
    "priority",
    "reassignment_count",
    "made_sla",
    "resolved_at",
    "closed_at"
]].to_string(index=False))

# Check whether SLA status changes
print("\nSLA consistency per incident")
print(df.groupby("number")["made_sla"].nunique().value_counts())

# Check multiple closure events
print("\nUnique closed incidents")
print(df.loc[df["incident_state"] == "Closed", "number"].nunique())
# Convert timestamp
df["sys_updated_at"] = pd.to_datetime(
    df["sys_updated_at"],
    format="%d/%m/%Y %H:%M"
)

# Sort events chronologically
df = df.sort_values(
    ["number", "sys_updated_at", "sys_mod_count"]
)

# Extract first and last events
first = df.groupby("number").head(1)
last = df.groupby("number").tail(1)

print("\nInitial SLA Status")
print(first["made_sla"].value_counts())

print("\nFinal SLA Status")
print(last["made_sla"].value_counts())

print("\nFinal Incident States")
print(last["incident_state"].value_counts())

# Investigate SLA transitions
print("\nSLA Transition Matrix")
print(pd.crosstab(
    first.set_index("number")["made_sla"],
    last.set_index("number")["made_sla"],
    rownames=["Initial"],
    colnames=["Final"]
))

# Multiple closure records
closed = df[df["incident_state"] == "Closed"]

print("\nClosure Frequency")
print(closed.groupby("number").size().value_counts())