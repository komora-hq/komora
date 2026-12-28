# Komora

How to run, test and check everything is in the README, under "Work on it".

## Python code

`backend/pyproject.toml` and `.pre-commit-config.yaml` are the authority; this is the summary. Run
`uvx pre-commit install` once per clone, and the hooks apply most of it on every commit.

- Python 3.14 (`backend/.python-version`, `requires-python`).
- Formatting: `ruff format`, which formats like black, with `line-length = 100`. It is set in
  `pyproject.toml` only, never in editor settings.
- Imports: ruff's isort rules, one import per line (`force-single-line`): never `from x import a, b`.
  Three groups with a blank line between them, each sorted alphabetically: the standard library, third
  party, then `komora`, which is first party.
- `ruff check --fix` removes unused imports, so don't keep one "for later".
- The hooks also trim trailing spaces, end every file with one newline, check YAML and refuse large
  files.
- Settings come from environment variables through pydantic-settings (`komora/settings.py`).
- Comments explain why, not what. Code, comments and docs are in English; what people see is in
  English and Ukrainian, through the translation files.
- A test that is known to be broken is skipped by name with `@pytest.mark.skip(reason=...)` in its
  file, never by removing a check from the release workflow.

## Database migrations

Always create a migration with Alembic's own command. Never write the file, its name or its revision id
by hand, and never copy an old migration to start a new one.

1. Change `backend/src/komora/models.py` first.
2. Make sure the development database is running and up to date. Either run `./dev.sh`, or from the
   repository root run this, then `cd backend && uv run --env-file ../dev.env alembic upgrade head`:

   ```sh
   docker compose --project-name komora-dev --env-file dev.env \
     --file compose.yaml --file compose.build.yaml --file compose.dev.yaml up --detach --wait db
   ```

   Without `--env-file`, Docker Compose would use `.env`, which belongs to `./start.sh`.
3. Generate the migration from the difference between the models and that database:
   `cd backend && uv run --env-file ../dev.env alembic revision --autogenerate -m "what changed"`.
   The message is lower case and short, such as "telegram notifications". Alembic names the file
   `YYYY_MM_DD_HHMM_<revision>_<message>.py` in `backend/src/komora/migrations/versions/`, and ruff
   tidies it.
4. Read the generated file and fix what Alembic cannot see by itself:
   - It does not notice renamed tables or columns: it drops and adds them, losing the data. Use
     `op.alter_column(..., new_column_name=...)` or `op.rename_table` instead.
   - A new column that cannot be empty needs a `server_default`, or existing rows make it fail.
   - Data changes, extensions, text search settings and SQL functions need `op.execute`.
   - Remove Alembic's `# ### commands auto generated ...` comments, and write a downgrade that works.
5. Check it: `uv run --env-file ../dev.env alembic upgrade head`, then `alembic downgrade -1` and
   `alembic upgrade head` again. `uv run --env-file ../dev.env alembic check` must then say that there is
   nothing new. Finally run `uv run pytest`: the tests build their database from the migrations.

Never change a migration that has been committed to `main`: databases out there have already run it. Add a new
one instead.
