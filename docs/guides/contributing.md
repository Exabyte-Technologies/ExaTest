# Source, development and documentation maintenance

ExaTest source is available under GPL-3.0 in the [GitHub repository](https://github.com/Exabyte-Technologies/ExaTest). Bundled General Sans uses its included font license. Preserve the repository license and font attribution when redistributing.

## Source layout

| Area | Contents |
| --- | --- |
| `backend/` | Django configuration, models, API/access/lifecycle/grading logic, migrations and tests |
| `frontend/src/` | React application, compatibility helpers, editors, review tools and tests |
| `docs/` | Markdown guide/reference sources, navigation manifest, diagrams and fictional screenshots |
| `frontend/docs-ui/`, `frontend/scripts/` | Static docs template/client/styles and generation/validation |
| `deploy/`, `compose.yaml`, `Dockerfile` | Production proxy, service orchestration and builds |
| `tools/` | Local previews, disposable integration/load and recovery rehearsals |

## Run checks

```sh
DEBUG=1 .venv/bin/python backend/manage.py test exams
DEBUG=1 .venv/bin/python backend/manage.py check
DEBUG=1 .venv/bin/python backend/manage.py makemigrations --check --dry-run
npm test --prefix frontend
npm run test:docs --prefix frontend
npm run build --prefix frontend
python3 tools/check_docs.py
python3 tools/docs_smoke_test.py http://localhost:8080
DEBUG=1 .venv/bin/python tools/update_docs_reference.py --check
docker compose --env-file .env.example config --quiet
```

Run capacity/recovery scripts only on an explicitly disposable installation. Tests write fictional attempts; do not aim them at a live class. Record native SEB/device checks separately from synthetic proofs and mobile browser emulation.

## Maintain documentation

Add/edit Markdown under `docs/` and register a page in the navigation manifest. Keep technical content in Technical. Relative Markdown links are rewritten to published guide routes. Screenshots/diagrams belong under docs assets, with meaningful descriptions/captions. Use fictional records and remove browser chrome, personal data, credentials and live student work from captures.

Run `tools/update_docs_reference.py` with the development Python environment to regenerate registry references; `--check` verifies they match current code. The feature coverage check maps current permission/command/settings/API definitions to documentation. Update both the guide/reference and coverage when functionality changes. Generated site files are build artifacts, not the canonical source. Existing repository reference links remain supported through source-to-route aliases.

## Build and serve

`npm run build --prefix frontend` builds the application and static docs. Vite serves/regenerates docs during local development. The Docker frontend stage includes docs sources and the proxy serves the generated tree. Documentation changes therefore deploy with the same reviewed source revision as the app.

The Tawk initializer lives in the docs template only, and its generated CSP hash must stay synchronized. Never move it into the global application HTML. See [security](security.md) before changing headers or exposing private material in public documentation.
