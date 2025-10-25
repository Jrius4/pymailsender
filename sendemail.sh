#!/usr/bin/env bash
set -euo pipefail

API_URL="${API_URL:-http://localhost:8000/send-email}"

log() {
  printf '%s | %s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$*" >&2
}

on_exit() {
  rc=$?
  if (( rc != 0 )); then
    log "ERROR sendemail.sh failed with exit code $rc"
  fi
}
trap on_exit EXIT

log "INFO Dispatching test email to $API_URL"

response="$(curl --fail --silent --show-error -X POST "$API_URL" \
  -H "Content-Type: application/json" \
  -d '{
       "to": ["recipient@example.com"],
       "subject": "Test Email",
       "body": "This is a test email",
       "html_body": "<h1>Test Email</h1><p>This is a test email</p>"
     }')"

log "INFO Email request completed successfully"
printf '%s\n' "$response"
