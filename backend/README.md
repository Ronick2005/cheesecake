# Cheesecake server

The API behind the dashboard and `ch`. [docs/architecture.md](../docs/architecture.md) explains how
the parts work together.

```
src/cheesecake/
  main.py          creates the FastAPI application
  config.py        settings from CHEESECAKE_... environment variables
  routers/         HTTP endpoints: who is asking, what they send, what they get
  services/        what Cheesecake does, without knowing about HTTP
  schemas.py       requests and responses, also the source of the TypeScript types
  database.py      SQLite access, and migrations/ with the schema
  security.py      passwords, tokens and limits on guessing
  runtime.py       what the running server keeps in memory
  background.py    health checks and looking for new commits
tests/             run against a pretend Docker and real Git repositories
```

To change the database, add the next number to `migrations/`, such as `0002_add_colors.sql`. It runs
once, at the next start.
