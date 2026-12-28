#!/usr/bin/env bash
# Deploys commits that passed CI. launchd runs it every 2 minutes on the production Mac (make autodeploy-on).
# CI moves the `production` branch to each main commit that passes; this pulls that branch and runs make prod-up.
# The Mac only makes outgoing requests: the repo is public, so a self-hosted runner could run a stranger's pull request.
set -euo pipefail

main() {
  cd "$(dirname "$0")/../.."
  mkdir -p .run
  local marker=.run/autodeploy-attempted target api

  # Paused while another branch or a tag is checked out (that is how a rollback stays in place).
  [ "$(git symbolic-ref -q --short HEAD || true)" = main ] || exit 0

  git fetch --quiet origin production
  target=$(git rev-parse FETCH_HEAD)
  # One attempt per commit: a broken build must not repeat every 2 minutes.
  [ "$(cat "$marker" 2>/dev/null || true)" != "$target" ] || exit 0

  # Someone pulled newer commits by hand: wait until CI passes them too, never build untested code.
  [ "$(git rev-parse HEAD)" = "$target" ] || ! git merge-base --is-ancestor "$target" HEAD || exit 0

  # Production stopped on purpose (make prod-down) stays stopped.
  [ -n "$(dc ps -q --status running postgres)" ] || exit 0

  echo "$target" > "$marker"
  trap 'log "FAILED $target. Fix it, then run: make prod-up"; notify "Deploy failed. See .run/autodeploy.log"' ERR
  log "deploying $target"
  git merge --ff-only "$target"
  make prod-backup
  make prod-up

  for _ in $(seq 30); do
    api=$(dc ps -q api)
    if docker exec "$api" curl -fsS http://localhost:8000/readyz; then
      echo
      log "deployed $target"
      # Each build leaves the previous image behind. Only this project's unused images go.
      docker image prune -f --filter label=com.docker.compose.project=datapulse || true
      exit 0
    fi
    sleep 4
  done
  false # not ready after 2 minutes: the ERR trap reports it
}

dc() { docker compose -f infra/compose/docker-compose.prod.yml --env-file .env.prod "$@"; }
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*"; }
notify() { osascript -e "display notification \"$1\" with title \"DataPulse\"" 2>/dev/null || true; }

set -E # the ERR trap also covers main()
main "$@"
exit # git merge may replace this file while it runs; bash must not read further
