# Isolated candidate acceptance

One bounded GitHub-hosted CI check on the named QA branch. Read-only repository permissions, checkout credentials not persisted, no deployment, production database, server keys, external provider calls, package installation, or publishing. The workflow checks the existing candidate using temporary fixture databases. The test job result, not this source commit, determines acceptance. No ongoing schedule is configured.
