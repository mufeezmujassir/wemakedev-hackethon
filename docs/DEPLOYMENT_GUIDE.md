# Deployment Guide

## Current status

No production deployment configuration was found in the repository. Do not deploy publicly from the current development setup. SQLite remains the supported development database; PostgreSQL compatibility has not been tested and must not be claimed.

## Required production topology

1. React frontend served from a static HTTPS origin.
2. FastAPI backend behind an HTTPS reverse proxy.
3. PostgreSQL (or another explicitly tested supported database) with migrations and backups.
4. Independent Omega worker with durable execution storage.
5. Restricted repair runner in a container or VM; never treat a Git worktree alone as isolation.
6. Persistent logs, audit events, workflow checkpoints, and repair evidence.

## Required configuration

Use environment or secret-manager values for JWT secrets, internal worker tokens, provider credentials, database URLs, CORS origins, timeout limits, concurrency limits, and repair policy. Never commit secrets or expose them through frontend APIs.

## Pre-deployment checklist

- Test the selected production database with the full backend suite and migrations.
- Configure HTTPS, secure headers, CORS, cookie/token policy, and rate limits.
- Configure health and readiness probes.
- Configure structured logs and retention.
- Validate backup and restore, including workflow/evidence records.
- Set bounded worker concurrency, leases, retries, provider cooldowns, and emergency stop.
- Deploy repair execution with filesystem/process/network restrictions.
- Verify SonarQube and GitHub credentials with least privilege.
- Run acceptance and security suites in a staging environment.
- Obtain explicit release approval; do not auto-merge or auto-deploy repairs.

## Local development

Backend and frontend currently use the documented Windows commands and SQLite development setup. The Omega worker requires a configured real `vendor:model` and internal token; it must fail closed when those values are absent.
