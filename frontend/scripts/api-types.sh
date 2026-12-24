#!/bin/sh
# Rewrites src/api/schema.d.ts from the server's own description of its API.
# The generator needs an older TypeScript than this project uses, so npx keeps it apart.
set -eu
cd "$(dirname "$0")/.."
description=$(mktemp)
trap 'rm -f "$description"' EXIT
(cd ../backend && uv run --quiet python -m komora.openapi) > "$description"
npx --yes -p typescript@5.9 -p openapi-typescript@7.13.0 openapi-typescript "$description" \
  --output src/api/schema.d.ts --root-types --root-types-no-schema-prefix
