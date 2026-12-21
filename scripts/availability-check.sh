#!/bin/bash
# Calls the frontend twice per second and prints time, HTTP code, version and pod.
# Use it during a rolling update or a pod deletion to prove there is no downtime.
#   ./scripts/availability-check.sh            (runs until Ctrl+C)
#   ./scripts/availability-check.sh 120        (runs 120 requests)
URL="http://$(minikube ip):30500/health"
COUNT=${1:-0}
OK=0; FAIL=0; i=0
trap 'echo; echo "Summary: $OK OK, $FAIL failed"; exit 0' INT
while [ "$COUNT" -eq 0 ] || [ "$i" -lt "$COUNT" ]; do
  i=$((i + 1))
  BODY=$(curl -s -m 2 -w ' HTTP=%{http_code}' "$URL")
  CODE=${BODY##*HTTP=}
  if [ "$CODE" = "200" ]; then
    OK=$((OK + 1))
    VERSION=$(echo "$BODY" | grep -o '"version":"[^"]*"' | cut -d'"' -f4)
    POD=$(echo "$BODY" | grep -o '"pod":"[^"]*"' | cut -d'"' -f4)
    echo "$(date +%T)  HTTP 200  version=$VERSION  pod=$POD"
  else
    FAIL=$((FAIL + 1))
    echo "$(date +%T)  NO ANSWER (HTTP $CODE)"
  fi
  sleep 0.5
done
echo "Summary: $OK OK, $FAIL failed"
