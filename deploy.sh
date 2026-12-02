#!/bin/sh
# Deploy Evidence Duel to Fly.io (needs `fly auth login` and a payment method on the Fly account).
set -eu
cd "$(dirname "$0")"
fly apps create evidence-duel --org personal 2>/dev/null || true
# Send the Groq key to Fly as a secret without printing it or putting it on the command line.
printf 'GROQ_API_KEY=%s\n' "$(cat .groq_api_key)" | fly secrets import --stage
fly deploy --ha=false --remote-only
fly scale count 1 --yes
fly status
