#!/bin/sh
# ELK add-on (D71): one-shot setup. Index template for dsd-logs-*, then the Kibana data view and saved objects.
# Safe to run again: every call overwrites.
set -e
ES=http://elasticsearch:9200 KB=http://kibana:5601
until curl -fs "$ES/_cluster/health?wait_for_status=yellow&timeout=5s" >/dev/null; do echo "waiting for elasticsearch"; sleep 3; done
curl -fsS -X PUT "$ES/_index_template/dsd-logs" -H 'Content-Type: application/json' -d @/elk/index-template.json; echo
until curl -fs "$KB/api/status" | grep -q '"level":"available"'; do echo "waiting for kibana"; sleep 5; done
curl -fsS -X POST "$KB/api/saved_objects/_import?overwrite=true" -H 'kbn-xsrf: setup' \
  -F file=@/elk/kibana-objects.ndjson; echo
curl -fsS -X POST "$KB/api/data_views/default" -H 'kbn-xsrf: setup' -H 'Content-Type: application/json' \
  -d '{"data_view_id":"dsd-logs","force":true}' >/dev/null
echo "ELK ready: http://localhost:5601"
