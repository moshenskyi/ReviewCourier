# Requirement: Replace Celery Beat with Daily Cron-Based Polling

Status: implemented on 2026-09-11. Deployment details are in `docs/RAILWAY.md`.

## Goal

Remove the always-running Celery Beat service and replace it with a cron-triggered polling job to reduce infrastructure usage and deployment complexity.

## Requirements

1. Remove Celery Beat from the deployment architecture.
2. Create a standalone polling command/job that:

   * starts independently from the web application;
   * finds all apps that are due for polling;
   * fetches new reviews from the corresponding provider;
   * persists new reviews and polling state;
   * schedules or performs required review deliveries;
   * exits after processing is complete.
3. The polling job must be idempotent and must not create duplicate reviews or deliveries.
4. Configure production polling to run **once per day** using the hosting provider's cron scheduler.

   Initial cron schedule:

   `0 17 * * *`

   The schedule is interpreted in UTC.
5. The polling frequency must be configurable so it can later be changed to every few hours or hourly without changing application logic.
6. Do not require an always-running scheduler process.
7. Keep Celery workers only for asynchronous workloads that require queue processing, retries, or background delivery.
8. Polling failures for one app must not prevent other apps from being processed.
9. Record polling execution information using the existing persistence/logging mechanism, including:

   * start time;
   * finish time;
   * apps processed;
   * reviews discovered;
   * failures.
10. Prevent overlapping polling runs, for example using a database-backed lock or another distributed locking mechanism.
11. The polling command must return a non-zero exit code if the job itself fails unexpectedly.

## Deployment

Expected production architecture:

`Web API → always running`

`Celery Worker → always running only if asynchronous delivery is required`

`PostgreSQL → persistent`

`Redis → only if required by Celery`

`Review Poller → cron job, once per day`

`Celery Beat → removed`

## Acceptance Criteria

* No Celery Beat process is running in staging or production.
* Review polling runs automatically once per day.
* The polling schedule can be changed through deployment configuration without modifying application code.
* New reviews are discovered and processed correctly.
* Running the poller twice does not duplicate reviews or deliveries.
* Two overlapping cron executions cannot process the same polling work simultaneously.
* Failure of one provider/app does not terminate processing of unrelated apps.
* The cron process terminates after completing its work.
* Existing tests remain green and new tests cover the cron polling flow.
* Deployment documentation and Docker/Railway configuration are updated accordingly.
