#!/bin/bash

API_URL="${API_URL:-http://127.0.0.1:8010/api/agent/discover-customers}"

keywords=(
  "diesel generator manufacturer china"
  "diesel generator factory china"
  "genset manufacturer china"
  "genset factory china"
  "diesel generating set manufacturer china"
  "diesel generating set factory china"
  "silent diesel generator manufacturer china"
  "silent diesel generator factory china"
  "industrial diesel generator manufacturer china"
  "industrial diesel generator factory china"
  "container diesel generator manufacturer china"
  "container diesel generator factory china"
  "cummins generator manufacturer china"
  "perkins generator manufacturer china"
  "weichai generator manufacturer china"
  "yuchai generator manufacturer china"
  "baudouin generator manufacturer china"
  "power generator manufacturer china"
  "power generation equipment manufacturer china"
  "emergency diesel generator manufacturer china"
)

for keyword in "${keywords[@]}"
do
  echo "=================================================="
  echo "RUNNING: $keyword"
  echo "=================================================="

  curl -s -X POST "$API_URL" \
    -H "Content-Type: application/json" \
    -d "{\"keyword\":\"$keyword\",\"country\":\"china\",\"source_engine\":\"brightdata\"}"

  echo ""
  echo ""
  sleep 2
done