# IT Incident Analytics & SLA Breach Prediction

**Which service desk tickets warrant early review?** I reconstructed 24,918 ticket histories from 141,712 ServiceNow events, analysed SLA outcomes in PostgreSQL and tested a model that flags risk at the first recorded triage.

**Main finding.** Moderate-priority tickets accounted for 8,321 of 9,115 flagged breaches (91.29%). Even within that priority, tickets that entered a waiting state had a much higher breach rate. A service desk could pilot follow-up reminders for those tickets while maintaining immediate escalation for urgent cases.

**Status** · Python pipeline, PostgreSQL analysis and model evaluation complete. Power BI relationships and DAX measures are in place. Report visuals are in progress.

## Where to investigate

The analysis treats the final `made_sla = False` as a breach. The source does not supply the contractual targets, pause rules or business calendars needed to reconstruct the SLA independently. All rates below use that working definition.

| Ticket history | Incidents | Breaches | Breach rate |
|---|---:|---:|---:|
| All incidents | 24,918 | 9,115 | 36.58% |
| Any recorded waiting state | 5,825 | 4,154 | 71.31% |
| No recorded waiting state | 19,093 | 4,961 | 25.98% |
| No reassignments | 13,549 | 2,928 | 21.61% |
| Three or more reassignments | 2,848 | 2,136 | 75.00% |

Waiting and reassignment groups overlap. The counts across the table cannot be added together.

### Recommended operational tests

1. **Review waiting tickets.** Among moderate-priority incidents, 3,895 of 5,463 with a wait breached (71.30%), compared with 4,426 of 18,003 without one (24.58%). Pilot a named follow-up owner at the first waiting event. Compare breach rates and time to the next update with a concurrent control group.
2. **Audit repeated handoffs.** Review a sample of tickets after the second reassignment. Record whether routing errors, missing information or specialist escalation explain the transfer. Track subsequent transfers and resolution time.
3. **Check urgent-ticket SLA rules.** The final flag indicates breaches for 265 of 270 critical and 406 of 408 high-priority incidents. Verify label meaning and priority-specific deadlines with the service owner before changing staffing.

These are proposed tests. Complex incidents may both wait longer and require more transfers. The data alone cannot show that eliminating a wait would prevent a breach.

## How the pipeline works

| Stage | Implementation |
|---|---|
| Explore | [Explore the raw log](src/explore.py) for missing values, state changes and repeated closures. |
| Transform | [Preprocess](src/preprocess.py) orders events by ticket, update timestamp and modification count. It retains all events and selects the last row per ticket for reporting. |
| Store | [Database connection](src/database.py) and [transactional loader](src/load_data.py) populate PostgreSQL. The incident number links one incident to many events. |
| Analyse | [Ten SQL queries](sql/business_analysis.sql) cover priority, monthly trends, categories, ownership, handoffs, reopened tickets, missing values and waiting intervals. |
| Predict | [Train and evaluate](src/train_model.py) compares two logistic regression models using chronological holdout data. |
| Report | Power BI uses Incidents as the single-direction filter source for IncidentEvents and Predictions through the number field. |

**Data quality.** Of 24,918 tickets, 1,556 lack a resolution timestamp. These tickets count toward SLA metrics but drop out of duration summaries. Across the remaining 23,362 tickets, median resolution was 22.10 hours, mean 178.17 hours and P90 381.55 hours. Durations are elapsed clock hours. Extreme values and 39 zero-hour records remain flagged for review.

## Predicting risk at initial triage

The first recorded event can occur after ticket creation. The model considers new or active tickets with zero modifications and an initially positive SLA flag. It checks timestamp order and uses eight first-event fields: priority, impact, urgency, category, subcategory, contact type, assignment group and location. One-hot encoding is fitted on training data only.

The final event supplies the outcome. Resolution dates can appear even in early rows, so the model excludes them along with closure fields, later transfers, waiting history and final ticket summaries.

| Split | Tickets | Selection |
|---|---:|---|
| Training | 12,737 | First observed, closed and last updated before 1 May 2016 |
| Excluded at cutoff | 2,713 | First observed before cutoff, final outcome unavailable at cutoff |
| Test | 7,443 | First observed on or after 1 May 2016 |

These splits cover 22,893 eligible incidents. The remaining 2,025 failed the entry criteria. The test set breach rate was 23.81%, compared with 36.58% across all tickets. Excluding unresolved training cases can underrepresent long-running incidents.

| Model | ROC-AUC | Average precision | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Priority only | 0.549 | 0.293 | 88.65% | 7.05% | 0.131 |
| Eight features | 0.730 | 0.488 | 50.56% | 43.34% | 0.467 |

At a 0.50 threshold, the full model caught 768 of 1,772 breaches and missed 1,004. It generated 751 false alerts and 4,920 true negatives. The priority baseline caught 125 breaches with 16 false alerts. Using the full model would add 643 correct alerts and 735 false alerts.

**Decision.** Evaluate the model as a review queue before considering automated escalation. Choose an alert budget on a separate validation period and measure recall at that budget. An always-compliant rule already achieves 76.19% accuracy on this test set, close to the full model's 76.42%.

## Run locally

Use Python, PostgreSQL and a PowerShell terminal at the repository root. Download the [UCI dataset](https://doi.org/10.24432/C57S4H) and extract the CSV to `data/raw/incident_event_log.csv`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
New-Item -ItemType Directory -Force -Path data/raw,data/processed,models
python src/explore.py
python src/preprocess.py
```

Create the database `incident_analytics`, connect to it and run `CREATE SCHEMA IF NOT EXISTS analytics;`. Create a local `.env` with DB_HOST, DB_PORT, DB_NAME, DB_USER and DB_PASSWORD. Use a database role with permission to create tables in this schema. Keep credentials out of Git.

```powershell
python src/database.py
python src/load_data.py
python src/train_model.py
```

The loader requires empty target table names and stops if either table exists. Skip it if both are already populated. Run the SQL file in pgAdmin. The training script reads the processed event CSV and writes models, metrics and `data/processed/sla_predictions.csv`.

For Power BI, import both PostgreSQL tables and the predictions CSV. Verify 24,918 incidents, 141,712 events and 7,443 predictions. Compute model metrics only from the predictions table.

## Data attribution

Amaral, C., Fantinato, M., & Peres, S. (2018). [Incident management process enriched event log](https://doi.org/10.24432/C57S4H). UCI Machine Learning Repository. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This project parses timestamps, aggregates event histories and derives reporting and modelling fields. It is an independent portfolio analysis of public data.
