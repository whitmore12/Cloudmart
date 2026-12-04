#!/usr/bin/env bash
# Update the CloudFront production link for Cloudmart/eCamp.
#
# What this does:
#   1) Deploys the current git HEAD to Elastic Beanstalk (origin)
#   2) Invalidates CloudFront cache so the production URL serves fresh content
#   3) Waits for invalidation completion
#   4) Verifies the production health and homepage endpoints
#
# Why invalidation is needed:
#   CloudFront sits in front of the EB origin. `eb deploy` updates EB, but
#   CloudFront may keep serving cached objects until invalidated/expired.
#   API caching is also disabled at the origin in application.py via
#   Cache-Control: no-store on /api/* (image routes excluded).
#
# Prereqs: aws CLI, eb CLI, valid AWS credentials/profile, and this repo.
#
# Usage:
#   ./scripts/update-production-link.sh
#   EB_ENV=cloudmart-env CF_DIST_ID=ET105IORISFM3 ./scripts/update-production-link.sh
#   ./scripts/update-production-link.sh --skip-deploy   # invalidate + verify only

set -euo pipefail

EB_ENV="${EB_ENV:-cloudmart-env}"
EB_REGION="${EB_REGION:-us-east-1}"
CF_DIST_ID="${CF_DIST_ID:-ET105IORISFM3}"
CF_URL="${CF_URL:-https://d2h2xplm1feih8.cloudfront.net}"
EB_ORIGIN_URL="${EB_ORIGIN_URL:-http://cloudmart-env.eba-wbku2kbr.us-east-1.elasticbeanstalk.com}"

SKIP_DEPLOY=false
INVALIDATION_PATHS=( "/api/*" "/" "/index.html" )

for arg in "$@"; do
  case "$arg" in
    --skip-deploy) SKIP_DEPLOY=true ;;
    -h|--help)
      sed -n '1,40p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      echo "Use --skip-deploy or --help" >&2
      exit 1
      ;;
  esac
done

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

require_cmd aws
require_cmd curl
if [[ "$SKIP_DEPLOY" == "false" ]]; then
  require_cmd eb
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "==Cloudmart production link update!!!!!!!!!!!!!=="
echo "Repo:        $REPO_ROOT"
echo "EB env:      $EB_ENV ($EB_REGION)"
echo "CloudFront:  $CF_DIST_ID"
echo "Prod URL:    $CF_URL"
echo

if [[ "$SKIP_DEPLOY" == "false" ]]; then
  echo "== 1) Deploy to Elastic Beanstalk =="
  eb deploy "$EB_ENV" --region "$EB_REGION"
  echo
  echo "== EB status =="
  eb status "$EB_ENV" --region "$EB_REGION" | grep -Ei "Deployed Version|Status|Health|CNAME" || true
  echo
else
  echo "== 1) Deploy skipped (--skip-deploy) =="
  echo
fi

echo "== 2) Create CloudFront invalidation =="
INV_ID="$(aws cloudfront create-invalidation \
  --distribution-id "$CF_DIST_ID" \
  --paths "${INVALIDATION_PATHS[@]}" \
  --query 'Invalidation.Id' \
  --output text)"
echo "Invalidation ID: $INV_ID"
echo "Paths: ${INVALIDATION_PATHS[*]}"
echo

echo "== 3) Wait for invalidation to complete =="
for i in $(seq 1 30); do
  STATUS="$(aws cloudfront get-invalidation \
    --distribution-id "$CF_DIST_ID" \
    --id "$INV_ID" \
    --query 'Invalidation.Status' \
    --output text)"
  echo "  [$i/30] $STATUS"
  if [[ "$STATUS" == "Completed" ]]; then
    break
  fi
  if [[ "$i" -eq 30 ]]; then
    echo "Timed out waiting for invalidation $INV_ID" >&2
    exit 1
  fi
  sleep 10
done
echo

echo "== 4) Verify production endpoints =="
echo "-- Health (CloudFront) --"
curl -fsS "$CF_URL/api/health" && echo
echo "-- Root status (CloudFront) --"
curl -s -o /dev/null -w "%{http_code}\n" "$CF_URL/"
echo "-- index.html status (CloudFront) --"
curl -s -o /dev/null -w "%{http_code}\n" "$CF_URL/index.html"
echo "-- Health (EB origin, fallback check) --"
curl -fsS "$EB_ORIGIN_URL/api/health" && echo

echo
echo "Done. Production link updated: $CF_URL"
