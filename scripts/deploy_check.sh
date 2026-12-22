#!/usr/bin/env bash
set -u

if [ "$#" -ne 1 ]; then
  echo "FAIL usage: scripts/deploy_check.sh https://<deployment-url>"
  exit 1
fi

BASE="${1%/}"
ok=0

health="$(curl -fsS "$BASE/api/health" 2>/dev/null)" && ok=1 || ok=0
if [ "$ok" -eq 1 ]; then echo "PASS health"; else echo "FAIL health"; exit 1; fi

token_json="$(curl -fsS -X POST "$BASE/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":400}' 2>/dev/null)" && ok=1 || ok=0
if [ "$ok" -eq 1 ] && printf '%s' "$token_json" | python -c 'import json,sys; d=json.load(sys.stdin); assert set(d)=={"token"} and d["token"]'; then
  echo "PASS eval token"
else
  echo "FAIL eval token"
  exit 1
fi

token="$(printf '%s' "$token_json" | python -c 'import json,sys; print(json.load(sys.stdin)["token"])')"
me="$(curl -fsS "$BASE/api/me" -H "Authorization: Bearer $token" 2>/dev/null)" && ok=1 || ok=0
if [ "$ok" -eq 1 ] && printf '%s' "$me" | python -c 'import json,sys; d=json.load(sys.stdin); assert d["profile"]["diet"]=="veg"'; then
  echo "PASS authenticated profile"
else
  echo "FAIL authenticated profile"
  exit 1
fi

search="$(curl -fsS "$BASE/api/restaurants?city=Pune&limit=20" -H "Authorization: Bearer $token" 2>/dev/null)" && ok=1 || ok=0
if [ "$ok" -eq 1 ] && printf '%s' "$search" | python -c 'import json,sys; d=json.load(sys.stdin); assert isinstance(d["items"], list)'; then
  echo "PASS restaurant search"
else
  echo "FAIL restaurant search"
  exit 1
fi

echo "PASS deploy check"
