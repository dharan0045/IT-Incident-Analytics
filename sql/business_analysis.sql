-- IT incident analytics | PostgreSQL | 10 read-only queries
-- In pgAdmin, connect to incident_analytics. Highlight one query and run it.
-- Data: https://archive.ics.uci.edu/dataset/498/incident+management+process+enriched+event+log
-- One final row per ticket in analytics.incidents. Multiple rows per ticket in incident_events.
-- Breach is the project's working interpretation of final made_sla = false.
-- Durations are elapsed hours. Missing durations are excluded from time statistics only.
-- These retrospective comparisons do not establish causation or supply model inputs.

-- 01 | How often did incidents miss the SLA?
-- The average of a binary indicator gives the fraction of ones.
SELECT COUNT(*) AS total_incidents,
       SUM(sla_breach) AS breaches,
       COUNT(*) FILTER (WHERE sla_breach = 0) AS compliant,
       ROUND(100 * AVG(sla_breach), 2) AS breach_pct,
       ROUND(100 * AVG(1 - sla_breach), 2) AS compliance_pct,
       COUNT(*) FILTER (WHERE resolution_hours IS NULL) AS missing_resolution
FROM analytics.incidents;

-- 02 | Which final priority has the highest breach rate?
-- Compare rates alongside counts. Critical tickets are a small group.
SELECT priority, COUNT(*) AS incidents, SUM(sla_breach) AS breaches,
       ROUND(100 * AVG(sla_breach), 2) AS breach_pct,
       COUNT(resolution_hours) AS timed_incidents,
       ROUND(AVG(resolution_hours)::numeric, 2) AS avg_hours,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hours,
       ROUND((PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS p90_hours
FROM analytics.incidents
GROUP BY priority
ORDER BY breach_pct DESC, priority;

-- 03 | How did the breach rate change by opening month?
-- LAG compares adjacent observed months. Check partial months before interpreting trends.
WITH monthly AS (
    SELECT DATE_TRUNC('month', opened_at)::date AS month_start,
           COUNT(*) AS incidents, SUM(sla_breach) AS breaches,
           100 * AVG(sla_breach) AS rate
    FROM analytics.incidents
    GROUP BY 1
)
SELECT month_start, incidents, breaches, ROUND(rate, 2) AS breach_pct,
       ROUND(rate - LAG(rate) OVER (ORDER BY month_start), 2) AS change_percentage_points
FROM monthly
ORDER BY month_start;

-- 04 | Which ten categories account for the most breaches?
-- Compute the share over all categories before applying LIMIT.
WITH totals AS (
    SELECT COALESCE(category, 'Unknown') AS category_name,
           COUNT(*) AS incidents, SUM(sla_breach) AS breaches
    FROM analytics.incidents
    GROUP BY 1
)
SELECT category_name, incidents, breaches,
       ROUND(100.0 * breaches / incidents, 2) AS breach_pct,
       ROUND(100.0 * breaches / NULLIF(SUM(breaches) OVER (), 0), 2) AS share_of_all_breaches_pct
FROM totals
ORDER BY breaches DESC, category_name
LIMIT 10;

-- 05 | Which final assignment groups warrant a closer look?
-- 100 is an adjustable minimum sample size. Final ownership alone cannot establish responsibility.
WITH groups_summary AS (
    SELECT assignment_group, COUNT(*) AS incidents, SUM(sla_breach) AS breaches,
           100 * AVG(sla_breach) AS rate
    FROM analytics.incidents
    WHERE assignment_group IS NOT NULL
    GROUP BY assignment_group
    HAVING COUNT(*) >= 100
)
SELECT DENSE_RANK() OVER (ORDER BY rate DESC) AS rate_rank,
       assignment_group, incidents, breaches, ROUND(rate, 2) AS breach_pct
FROM groups_summary
ORDER BY rate_rank, assignment_group;

-- 06 | How does the outcome vary with reassignment count?
WITH buckets AS (
    SELECT CASE WHEN reassignment_count >= 3 THEN '3+'
                ELSE reassignment_count::text END AS reassignments,
           sla_breach, resolution_hours
    FROM analytics.incidents
)
SELECT reassignments, COUNT(*) AS incidents, SUM(sla_breach) AS breaches,
       ROUND(100 * AVG(sla_breach), 2) AS breach_pct,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hours
FROM buckets
GROUP BY reassignments
ORDER BY reassignments;

-- 07 | Do reopened tickets show different outcomes?
SELECT CASE WHEN reopen_count > 0 THEN 'Reopened' ELSE 'Never reopened' END AS reopen_status,
       COUNT(*) AS incidents, SUM(sla_breach) AS breaches,
       ROUND(100 * AVG(sla_breach), 2) AS breach_pct,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hours
FROM analytics.incidents
GROUP BY 1
ORDER BY 1;

-- 08 | How do weekend and weekday openings compare within each priority?
SELECT priority, CASE WHEN is_weekend = 1 THEN 'Weekend' ELSE 'Weekday' END AS opened_on,
       COUNT(*) AS incidents, SUM(sla_breach) AS breaches,
       ROUND(100 * AVG(sla_breach), 2) AS breach_pct
FROM analytics.incidents
GROUP BY 1, 2
ORDER BY 1, 2;

-- 09 | Are missing resolution times concentrated in one SLA outcome?
-- Keep tickets with missing durations in the denominator.
SELECT sla_breach, COUNT(*) AS incidents, COUNT(resolution_hours) AS timed_incidents,
       COUNT(*) - COUNT(resolution_hours) AS missing_times,
       ROUND(100.0 * (COUNT(*) - COUNT(resolution_hours)) / COUNT(*), 2) AS missing_pct,
       COUNT(*) FILTER (WHERE resolution_hours = 0) AS zero_hours,
       ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours))::numeric, 2) AS median_hours
FROM analytics.incidents
GROUP BY sla_breach
ORDER BY sla_breach;

-- 10 | How do recorded waits relate to breach rates?
-- LEAD estimates time to the next event. Final events have no observable next interval.
-- Aggregate each ticket before joining so repeated updates do not inflate ticket counts.
-- Time in a waiting state does not necessarily count against the SLA clock.
WITH timeline AS (
    SELECT number, incident_state, sys_updated_at,
           LEAD(sys_updated_at) OVER (
               PARTITION BY number ORDER BY sys_updated_at, sys_mod_count, event_id
           ) AS next_at
    FROM analytics.incident_events
), waits AS (
    SELECT number,
           BOOL_OR(incident_state LIKE 'Awaiting%') AS had_wait,
           SUM(EXTRACT(EPOCH FROM (next_at - sys_updated_at)) / 3600.0)
               FILTER (WHERE incident_state LIKE 'Awaiting%') AS wait_hours
    FROM timeline
    GROUP BY number
)
SELECT w.had_wait, COUNT(*) AS incidents, SUM(i.sla_breach) AS breaches,
       ROUND(100 * AVG(i.sla_breach), 2) AS breach_pct,
       ROUND(AVG(CASE WHEN w.had_wait THEN w.wait_hours ELSE 0 END), 2) AS avg_wait_hours
FROM analytics.incidents AS i
JOIN waits AS w ON w.number = i.number
GROUP BY w.had_wait
ORDER BY w.had_wait;
