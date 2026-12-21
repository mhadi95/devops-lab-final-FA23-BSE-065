#!/bin/bash
# Compares two Locust runs (before and after horizontal scaling).
#   ./scripts/compare-results.sh load-testing/results/before load-testing/results/after
# Each argument is the --csv prefix used when Locust was run.
row() {   # prints the "Aggregated" line of <prefix>_stats.csv
  awk -F, -v label="$2" 'NR==1{for(i=1;i<=NF;i++){gsub(/"/,"",$i);h[$i]=i}} /Aggregated/{
    gsub(/"/,"");
    printf "%-10s %10s %10s %12s %10s %10s %10s\n", label, $h["Request Count"], $h["Failure Count"],
      sprintf("%.1f",$h["Average Response Time"]), $h["95%"], $h["99%"], sprintf("%.1f",$h["Requests/s"])}' "$1_stats.csv"
}
printf "%-10s %10s %10s %12s %10s %10s %10s\n" "Run" "Requests" "Failures" "Avg (ms)" "p95 (ms)" "p99 (ms)" "Req/s"
row "$1" "before"
row "$2" "after"
