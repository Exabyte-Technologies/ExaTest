# Runner sources

The runner combines [Judge0 CE 1.13.1](https://github.com/judge0/judge0/tree/v1.13.1), its installed language catalog, and [IOI Isolate 2.7](https://github.com/ioi/isolate/tree/v2.7). Isolate 2 supports current Linux cgroup v2; CPU accounting is always enabled in cgroup mode, so the image removes Judge0's obsolete `--cg-timing` switches. The wrapper delegates the worker container's own cgroup subtree and keeps the API's credentials out of startup log output. No ExaTest application files, media, database, or Docker socket are mounted in this deployment.

The unmodified Isolate release source and its license are vendored in `vendor/isolate/` and included in the built image. Original release archive SHA-256: `2a2102aaf10efdb1d2eedcaaafe343a838407e2e21bca8594f8d74cf22915628`. Source URL: `https://codeload.github.com/ioi/isolate/tar.gz/refs/tags/v2.7`.

Judge0's Ruby source remains in `/api` in its official base image. The Dockerfile records every integration change. Isolate is built for the native Linux VM architecture; official language runtimes use amd64, which Docker Desktop can emulate for local checks. Production should use a dedicated Linux VM and verified runtime versions. Full setup and validation instructions are maintained in the platform's coding documentation.

`backend/exams/fixtures/runner_editor_languages.json` contains only IDs and display names extracted from Judge0 CE 1.13.1 `/api/db/languages/active.rb` in the pinned image. It supplies editor language choices when execution is disabled; it does not assert that any runtime is installed or running. Enabling execution uses the live authenticated catalog and validates runtime versions.
