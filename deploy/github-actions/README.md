# Release workflow

The actual workflow file lives at `.github/workflows/release.yml` (repo root) —
that is the only path GitHub Actions will discover and run. This folder exists
per the master build spec's monorepo layout; treat it as a pointer, not a
duplicate copy to keep in sync.

Required repo secrets (see `.env.example` for the same list):

- `DOCKER_REGISTRY_URL`
- `DOCKER_REGISTRY_USERNAME`
- `DOCKER_REGISTRY_PASSWORD`

Optional repo variable:

- `VITE_API_BASE_URL` — baked into the frontend build at image-build time.

Deploying the built images to a host is a manual/documented step (see
`docs/architecture/` and `deploy/docker-compose.prod.yml`), not automated in
the workflow — this repo doesn't know the target host's access model.
