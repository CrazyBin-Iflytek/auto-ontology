#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
# The app runs the committed adapter. Only the probe's loopback target changes.
sed 's@http://127\.0\.0\.1:11434@http://host.docker.internal:11434@' dev_tools/defa41/live_probe.py |
  docker exec -i -u 1000 defa41-backend python - --output /tmp/e7-probe.json
docker exec -u 1000 defa41-backend cat /tmp/e7-probe.json > .multica/e7/receipts/probe.json
