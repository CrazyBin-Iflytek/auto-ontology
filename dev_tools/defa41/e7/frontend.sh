#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Build from the pinned worktree with already-present packages and font files.
set -euo pipefail
rev=$(git rev-parse 30f8831e^{commit})
state=.multica/e7
test -s "$state/font-responses.cjs"
compgen -G "$state/fonts/*.woff2" >/dev/null
test -d frontend/node_modules/.pnpm
mkdir -p "$state/source"
git archive "$rev" frontend | tar -xC "$state/source"
test ! -e "$state/source/frontend/.next"
cmp frontend/node_modules/.pnpm/lock.yaml "$state/source/frontend/pnpm-lock.yaml"
cp -a frontend/node_modules "$state/source/frontend/"
cp "$state/font-responses.cjs" "$state/source/fonts.cjs"
cd "$state/source/frontend"
export NEXT_OUTPUT=standalone PYTHON_API_URL=http://auto-ontology:3001 NEXT_TELEMETRY_DISABLED=1
export NEXT_FONT_GOOGLE_MOCKED_RESPONSES="$PWD/../fonts.cjs"
unshare -Urn bash -ec 'ip link set lo up; ./node_modules/.bin/next build'
