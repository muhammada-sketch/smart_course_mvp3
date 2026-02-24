#!/usr/bin/env bash
# Renders all Mermaid diagrams in docs/ to named SVG files organized by category
#
# Output structure:
#   docs/rendered/
#   ├── architecture/       system-wide diagrams
#   ├── sequences/          sequence diagrams (auth, publishing, enrollment)
#   ├── temporal/           Temporal workflow diagrams
#   ├── event-flow/         analytics event flow + redis caching strategy
#   └── database-schemas/   ER diagrams per service
#
# Usage:
#   bash scripts/render-diagrams.sh
#   npm run render-docs

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DOCS_DIR="$PROJECT_ROOT/docs"
OUT="$DOCS_DIR/rendered"
CONFIG="$DOCS_DIR/mermaid.config.json"
MMDC="$PROJECT_ROOT/node_modules/.bin/mmdc"

if [ ! -f "$MMDC" ]; then
  echo "ERROR: mmdc not found. Run 'npm install' first."
  exit 1
fi

# Create output folders
mkdir -p "$OUT/architecture" "$OUT/sequences" "$OUT/temporal" "$OUT/event-flow" "$OUT/database-schemas"

TMP="$OUT/.tmp"
mkdir -p "$TMP"

echo "Rendering Mermaid diagrams..."
echo ""

# ── system-architecture.md (11 diagrams) ───────────────────────────────────
echo "Processing: system-architecture.md"
"$MMDC" -i "$DOCS_DIR/system-architecture.md" -o "$TMP/sa.svg" -c "$CONFIG"

mv -f "$TMP/sa-1.svg"  "$OUT/architecture/system-architecture.svg"
mv -f "$TMP/sa-2.svg"  "$OUT/architecture/layered-service-architecture.svg"
mv -f "$TMP/sa-3.svg"  "$OUT/architecture/tech-stack.svg"
mv -f "$TMP/sa-4.svg"  "$OUT/sequences/sequence-auth-flow.svg"
mv -f "$TMP/sa-5.svg"  "$OUT/sequences/sequence-course-publishing.svg"
mv -f "$TMP/sa-6.svg"  "$OUT/sequences/sequence-enrollment.svg"
mv -f "$TMP/sa-7.svg"  "$OUT/event-flow/analytics-event-flow.svg"
mv -f "$TMP/sa-8.svg"  "$OUT/event-flow/redis-caching-strategy.svg"
mv -f "$TMP/sa-9.svg"  "$OUT/temporal/temporal-workflow-architecture.svg"
mv -f "$TMP/sa-10.svg" "$OUT/architecture/network-topology.svg"
mv -f "$TMP/sa-11.svg" "$OUT/architecture/data-isolation-model.svg"
echo ""

# ── database-schemas.md (4 diagrams) ───────────────────────────────────────
echo "Processing: database-schemas.md"
"$MMDC" -i "$DOCS_DIR/database-schemas.md" -o "$TMP/db.svg" -c "$CONFIG"

mv -f "$TMP/db-1.svg" "$OUT/database-schemas/database-schema-user-service.svg"
mv -f "$TMP/db-2.svg" "$OUT/database-schemas/database-schema-course-service.svg"
mv -f "$TMP/db-3.svg" "$OUT/database-schemas/database-schema-enrollment-service.svg"
mv -f "$TMP/db-4.svg" "$OUT/database-schemas/database-schema-analytics-service.svg"
echo ""

rm -rf "$TMP"

echo "Done. Final structure:"
find "$OUT" -name "*.svg" | sort
