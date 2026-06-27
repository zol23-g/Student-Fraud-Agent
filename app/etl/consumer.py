# etl/consumer.py — full corrected file

import json, logging, threading, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from kafka import KafkaConsumer
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger(__name__)

# Topic name = prefix.database.table → safe.safe.students
TOPIC  = os.getenv("KAFKA_TOPIC", "safe.safe.students")
BROKER = os.getenv("KAFKA_BROKER", "127.0.0.1:9092")
BATCH  = 100
counter = 0

def start():
    from app.etl.neo4j_loader import init_schema, upsert_student, run_gds
    init_schema()
    def create_consumer():
        return KafkaConsumer(
            TOPIC,
            bootstrap_servers=[BROKER],
            group_id="student-fraud-etl",
            auto_offset_reset="earliest",
            value_deserializer=lambda m: json.loads(m.decode("utf-8", errors="replace")),
            security_protocol="PLAINTEXT",
            request_timeout_ms=30000,
            session_timeout_ms=25000,
            heartbeat_interval_ms=8000,
            max_poll_interval_ms=300000,
        )

    consumer = create_consumer()
    log.info(f"Connected to {BROKER} — listening on: {TOPIC}")
    global counter

    while True:
        try:
            for msg in consumer:
                try:
                    raw     = msg.value
                    payload = raw.get("payload", raw)
                    op      = payload.get("op", "r")

                    if op == "d":
                        continue

                    after = payload.get("after")
                    if not after:
                        continue

                    upsert_student(after)
                    counter += 1
                    log.info(f"  [{counter}] Loaded student id={after.get('id')} name={after.get('full_name')}")

                    if counter % BATCH == 0:
                        log.info(f"  {counter} records loaded — running GDS...")
                        threading.Thread(target=run_gds, daemon=True).start()

                except Exception as e:
                    log.error(f"Error processing message: {e}", exc_info=True)
                    continue

        except ValueError as e:
            # Workaround for occasional selector/unregister issues on Windows
            log.warning("Kafka consumer ValueError (invalid fd) — recreating consumer: %s", e)
            try:
                consumer.close()
            except Exception:
                pass
            time.sleep(1)
            consumer = create_consumer()
            log.info("Reconnected to broker — listening on: %s", TOPIC)
            continue

        except Exception as e:
            log.error("Unexpected consumer error: %s", e, exc_info=True)
            try:
                consumer.close()
            except Exception:
                pass
            time.sleep(5)
            consumer = create_consumer()
            log.info("Recreated consumer after error — listening on: %s", TOPIC)

if __name__ == "__main__":
    start()