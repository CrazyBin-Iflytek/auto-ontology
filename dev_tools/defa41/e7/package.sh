#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Offline, local-only image assembly. See README for standalone build inputs.
set -euo pipefail
base=auto-ontology:defa41-full-local-cache
test "$(docker image inspect "$base" --format '{{.Id}}')" = sha256:28475a10d7b41bb4053aa9412113f34b1a8ef9ddd1874e41633c30465c396b86
rev=$(git rev-parse 30f8831e^{commit})
e=.multica/e7
f=$e/source/frontend
mkdir -p "$e"/{filter,back/app,web/frontend/public,web/migrate,receipts}
cp -L /usr/sbin/nft $(ldd /usr/sbin/nft|awk '/=>/{print $3}') /lib64/ld-linux-x86-64.so.2 "$e/filter"
git archive "$rev" auto_ontology unstructured_ao alembic alembic.ini pyproject.toml uv.lock | tar -xC "$e/back/app"
git show "$rev:Dockerfile" | sed -n "/^COPY .*<<'EOF' .*entrypoint.sh/,/^EOF$/{ /^COPY /d; /^EOF$/d; p; }" > "$e/back/entrypoint.sh"
test -s "$e/back/entrypoint.sh"
cp -a "$f/.next/standalone/frontend/." "$e/web/frontend/"
cp -a "$f/.next/static" "$e/web/frontend/.next/"
cp -a "$f/public/." "$e/web/frontend/public/"
cp -a "$e/fonts" "$e/web/frontend/public/cached-fonts"
cp -a "$f"/{prisma,prisma.config.ts,node_modules} "$e/web/migrate/"
cp "$(which node)" "$e/web/node"
for part in back web; do
  cp dev_tools/defa41/e7/guard.sh "$e/$part/"
  cp dev_tools/defa41/e7/identify.py "$e/$part/"
  cp "$e/back/app/auto_ontology/infra/postgres.py" "$e/$part/postgres.py"
  cp -a "$e/filter" "$e/$part/"
  (cd "$e/$part"; find . -type f ! -name sums ! -name Dockerfile -print0 |sort -z|xargs -0 sha256sum > sums)
  cat > "$e/$part/Dockerfile" <<DOCKER
FROM $base
USER root
RUN rm -rf /app && mkdir /app
WORKDIR /app
COPY filter /filter
COPY --chmod=0755 guard.sh /guard
COPY sums /sums
COPY identify.py postgres.py /e7/
LABEL org.opencontainers.image.revision=$rev
ENTRYPOINT ["/usr/bin/tini","--","/guard"]
DOCKER
done
cat >> "$e/back/Dockerfile" <<'DOCKER'
COPY app /app
COPY --chmod=0755 entrypoint.sh /usr/local/bin/entrypoint.sh
CMD ["/usr/local/bin/entrypoint.sh","server"]
DOCKER
cat >> "$e/web/Dockerfile" <<'DOCKER'
COPY node /usr/local/bin/node
COPY --chown=1000:1000 frontend /app/frontend
COPY migrate /app/migrate
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
ENV PRISMA_SCHEMA_ENGINE_BINARY=/app/migrate/node_modules/.pnpm/@prisma+engines@7.7.0/node_modules/@prisma/engines/schema-engine-debian-openssl-1.1.x
HEALTHCHECK NONE
CMD ["node","frontend/server.js"]
DOCKER
for part in back web; do
  roles="auto-ontology auto-ontology-migrate ingestion-service"
  if [ "$part" = web ]; then roles="frontend-migrate auto-ontology-frontend"; fi
  args=()
  for role in $roles; do args+=(-t "defa41-e7:$role-30f8831e"); done
  docker build --network none --pull=false --progress plain "${args[@]}" "$e/$part" > "$e/$part.log" 2>&1
  for role in $roles; do docker image inspect "defa41-e7:$role-30f8831e" --format '{{.Id}} {{.Size}} {{json .RepoTags}}'; done
done
