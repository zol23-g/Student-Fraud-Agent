#!/bin/bash
# Wait for Debezium to be ready
echo "Waiting for Debezium..."
until curl -sf http://localhost:8083/connectors > /dev/null; do sleep 3; done
echo "Debezium ready."

curl -X POST http://localhost:8083/connectors \
  -H "Content-Type: application/json" \
  -d '{
    "name": "students-connector",
    "config": {
      "connector.class": "io.debezium.connector.mysql.MySqlConnector",
      "database.hostname": "host.docker.internal",
      "database.port": "3306",
      "database.user": "root",
      "database.password": "root",
      "database.server.id": "2",
      "topic.prefix": "safe",
      "database.include.list": "safe",
      "table.include.list": "safe.students",
      "schema.history.internal.kafka.topic": "schema-changes-safe",
      "schema.history.internal.kafka.bootstrap.servers": "kafka:29092",
      "snapshot.mode": "initial",
      "include.schema.changes": "false"
    }
  }'
echo "Connector registered."