# cumplo-historian

## Overview
FastAPI service that remembers how the opportunities published by Cumplo change over time. It never calls Cumplo: it
records what cumplo-spotter reads.

## Architecture
- `models.py`: what is remembered about each opportunity.
- `business/history.py`: pure rules that decide what is worth storing.
- `business/fill_speed.py`: how long opportunities take to get funded.
- `ports/` and `integrations/firestore/`: where it's stored, in the `market` database. No other service can read it.
- `dependencies.py`: connects ports to adapters.

| Event | Route | Records |
|---|---|---|
| `funding_request.available` | `POST /history/conditions` | A point only when a condition changes |
| `funding_request.listed` | `POST /history/listing` | When each opportunity appears, is funded and disappears |

## Rules
- A repeated or older message has no effect. Readings are ordered by when they were published, not by when they arrive.
- An opportunity is gone after 3 readings without it. A failed reading publishes nothing, so it never counts.
- cumplo-spotter only reads during the day. What happens between two distant readings has no known time, so it's never
  used to measure speed. `Moment.is_precise` decides it.
- An opportunity that disappears without being seen as funded is `gone_unfunded`. Don't assume that it was funded.

## Build & Run
- Install deps: `poetry install`
- Start locally: `make start` (Docker Compose)
- Build image: `make build`

Python 3.13, Poetry 2.4.x.

## Code Quality
- Auto-fix lint + format: `make format`
- Verify code quality (CI gate): `make lint`
- Unit tests: `poetry run pytest`
- Every test, with the Firestore emulator: `make integration`. CI doesn't run the integration tests, so run them when
  changing `integrations/`.

## Git Workflow
- Branch prefixes: `feat/`, `fix/`, `chore/`, `ci/`. Conventional-commit subjects.
- `master` is protected: every change needs a **PR + code-owner review** (`@cnsfeir-reviewer`).
  **Never push to `master` directly** — it is rejected. Open a PR.

## Build and deploy
- Images are built by `cloudbuild.yaml` on every push to `master` and deployed to Cloud Run, in Santiago.
- No registry key exists anywhere: builds mount a short-lived token as a BuildKit secret.

## Before Committing
- [ ] Run `make format`, then `make lint` and ensure it passes.
- [ ] No hardcoded secrets or credential files committed. This repository is public.
