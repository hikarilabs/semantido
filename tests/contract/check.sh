#!/usr/bin/env bash
# Usage: tests/contract/check.sh PATH_TO_OSSIE_CONVERTERS  (checked out with submodules)
set -euo pipefail
C=$(cd "$1" && pwd)
ROOT=$PWD
OUT=build/contract
rm -rf "$OUT"
uv run --no-sync python tests/contract/export.py "$OUT"

for doc in "$OUT"/*.yaml examples/*/exports/*.ossie.yaml; do
  uv run --no-project "$C/ossie/validation/validate.py" "$doc"
done

uv run --project "$C/cube" --locked --no-dev ossie-cube export -i "$OUT/plain.yaml" -o "$OUT/cube"
uv run --project "$C/databricks" --no-dev ossie-databricks deploy "$OUT/plain.yaml" -o "$OUT/databricks" --catalog main --schema semantic
uv run --project "$C/snowflake" --locked --no-dev ossie-snowflake ossie-to-snowflake -i "$OUT/plain.yaml" -o "$OUT/snowflake.yaml"

# The database column is nm; the Python attribute is party_name.
grep -q 'sql: nm$' "$OUT/cube/model/cubes/party.yml"
grep -q 'expr: nm$' "$OUT/databricks/metric_views/party.yaml"
grep -q 'expr: nm$' "$OUT/snowflake.yaml"

# A known refusal must stay a refusal, never become a silent change.
if uv run --project "$C/cube" --locked --no-dev ossie-cube export -i "$OUT/contract.yaml" -o "$OUT/refused" 2> "$OUT/cube.err"; then
  echo "Cube now accepts two joins to one dataset; update docs/guides/ossie.md" && exit 1
fi
grep -q 'one join per target' "$OUT/cube.err"

# The merged ossie-semantido converter must keep working on this version of semantido.
(cd "$C/semantido" && uv run --locked --with-editable "$ROOT" pytest -q)
