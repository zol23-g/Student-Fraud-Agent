from neo4j import GraphDatabase
import os, logging
from dotenv import load_dotenv
from app.etl.decrypt import decrypt_field
load_dotenv()
log = logging.getLogger(__name__)

driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
)

# ── Constraints (run once on startup) ────────────────────────
def init_schema():
    with driver.session() as s:
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (s:Student) REQUIRE s.id IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (e:Email)   REQUIRE e.address IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (p:Phone)   REQUIRE p.number IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (i:IP)      REQUIRE i.address IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (a:Address) REQUIRE a.value IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (x:SSN)     REQUIRE x.value IS UNIQUE")
        log.info("Neo4j schema initialized")

# ── Upsert one student record ─────────────────────────────────
UPSERT_STUDENT = """
MERGE (s:Student {id: $id})
SET
  s.name              = $full_name,
  s.first_name        = $first_name,
  s.last_name         = $last_name,
  s.age               = $age,
  s.gender            = $gender,
  s.dob               = $date_of_birth,
  s.application_date  = $application_date,
  s.program           = $program_number,
  s.status            = $status,
  s.fraud_rating      = $fraud_rating,
  s.fraud_ring_flag   = $fraud_ring_flag,
  s.fraud_level       = $fraud_level,
  s.fraud_desc        = $fraud_desc,
  s.ip_fraud_rating   = $ip_fraud_rating,
  s.email_rating      = $email_rating,
  s.phone_fraud_rating= $phone_fraud_rating,
  s.ssn_rating        = $ssn_rating,
  s.address_fraud_rating = $address_fraud_rating,
  s.disposable_email  = $disposable_email,
  s.ip_vpn            = $ip_vpn,
  s.ip_tor            = $ip_tor,
  s.ip_proxy          = $ip_proxy,
  s.data_breaches     = $number_of_data_breaches,
  s.breached_data     = $data_exposed_in_breaches,
  s.first_time        = $first_time_applicant,
  s.city_ip           = $city_ip,
  s.country_ip        = $country_ip
"""

# ── Link shared identity nodes ────────────────────────────────
LINK_EMAIL = """
MATCH (s:Student {id: $id})
OPTIONAL MATCH (s)-[old:HAS_EMAIL]->(:Email)
DELETE old
WITH s
MERGE (e:Email {address: $email})
MERGE (s)-[:HAS_EMAIL]->(e)
"""

LINK_PHONE = """
MATCH (s:Student {id: $id})
OPTIONAL MATCH (s)-[old:HAS_PHONE]->(:Phone)
DELETE old
WITH s
MERGE (p:Phone {number: $phone})
MERGE (s)-[:HAS_PHONE]->(p)
"""

LINK_ADDRESS = """
MATCH (s:Student {id: $id})
OPTIONAL MATCH (s)-[old:HAS_ADDRESS]->(:Address)
DELETE old
WITH s
MERGE (a:Address {value: $addr})
MERGE (s)-[:HAS_ADDRESS]->(a)
"""

LINK_SSN = """
MATCH (s:Student {id: $id})
OPTIONAL MATCH (s)-[old:HAS_SSN]->(:SSN)
DELETE old
WITH s
MERGE (x:SSN {value: $ssn})
MERGE (s)-[:HAS_SSN]->(x)
"""

LINK_IP = """
MATCH (s:Student {id: $id})
MERGE (i:IP {address: $ip})
SET i.vpn=$vpn, i.tor=$tor, i.proxy=$proxy, i.city=$city, i.country=$country
MERGE (s)-[r:USED_IP]->(i)
SET r.last_seen = timestamp()
"""

ENCRYPTED_FIELDS = ["email_address", "phone_number", "full_name",
                     "address_line_1", "zip_code", "date_of_birth", "ssn"]


def upsert_student(record: dict):
    key = os.getenv("ENCRYPTION_KEY")
    for f in ENCRYPTED_FIELDS:
        if record.get(f):
            record[f] = decrypt_field(record[f], key, field_name=f)
    sid = record.get("id") or record.get("record_id")
    if not sid:
        return

    def clean(v):
        return None if v in ("", "null", "NULL", "None", None) else v

    with driver.session() as s:
        s.run(UPSERT_STUDENT,
            id=sid,
            full_name=clean(record.get("full_name")),
            first_name=clean(record.get("first_name")),
            last_name=clean(record.get("last_name")),
            age=record.get("age"),
            gender=clean(record.get("gender")),
            date_of_birth=clean(record.get("date_of_birth")),
            application_date=clean(record.get("application_date")),
            program_number=clean(record.get("program_number")),
            status=clean(record.get("status")),
            fraud_rating=clean(record.get("fraud_rating")),
            fraud_ring_flag=clean(record.get("fraud_ring_flag")),
            fraud_level=clean(record.get("fraud_level")),
            fraud_desc=clean(record.get("fraud_desc")),
            ip_fraud_rating=clean(record.get("ip_fraud_rating")),
            email_rating=clean(record.get("email_rating")),
            phone_fraud_rating=clean(record.get("phone_fraud_rating")),
            ssn_rating=clean(record.get("ssn_rating")),
            address_fraud_rating=clean(record.get("address_fraud_rating")),
            disposable_email=clean(record.get("disposable_email")),
            ip_vpn=clean(record.get("ip_vpn")),
            ip_tor=clean(record.get("ip_tor")),
            ip_proxy=clean(record.get("ip_proxy")),
            number_of_data_breaches=clean(record.get("number_of_data_breaches")),
            data_exposed_in_breaches=clean(record.get("data_exposed_in_breaches")),
            first_time_applicant=clean(record.get("first_time_applicant")),
            city_ip=clean(record.get("city_ip")),
            country_ip=clean(record.get("country_ip")),
        )

        # Link identity nodes
        if email := clean(record.get("email_address")):
            s.run(LINK_EMAIL, id=sid, email=email.lower().strip())

        if phone := clean(record.get("phone_number")):
            s.run(LINK_PHONE, id=sid, phone=phone.strip())

        if ip := clean(record.get("ip_address")):
            s.run(LINK_IP, id=sid, ip=ip,
                  vpn=clean(record.get("ip_vpn")),
                  tor=clean(record.get("ip_tor")),
                  proxy=clean(record.get("ip_proxy")),
                  city=clean(record.get("city_ip")),
                  country=clean(record.get("country_ip")))

        if addr := clean(record.get("address_line1cleaned") or record.get("address_line_1")):
            s.run(LINK_ADDRESS, id=sid, addr=addr.strip())

        if ssn := clean(record.get("ssn")):
            s.run(LINK_SSN, id=sid, ssn=ssn.strip())

    log.info(f"  Upserted student {sid} ({clean(record.get('full_name'))})")


# ── Run GDS algorithms (call after bulk load) ─────────────────
GDS_PROJECT = """
CALL gds.graph.project(
  'studentFraud',
  ['Student','Email','Phone','IP','Address','SSN'],
  {
    HAS_EMAIL:   {orientation:'UNDIRECTED'},
    HAS_PHONE:   {orientation:'UNDIRECTED'},
    USED_IP:     {orientation:'UNDIRECTED'},
    HAS_ADDRESS: {orientation:'UNDIRECTED'},
    HAS_SSN:     {orientation:'UNDIRECTED'}
  }
)
"""

def run_gds():
    with driver.session() as s:
        # Drop if exists
        s.run("CALL gds.graph.drop('studentFraud', false)")
        s.run(GDS_PROJECT)

        # PageRank — connectivity influence
        s.run("""
            CALL gds.pageRank.write('studentFraud', {
              writeProperty: 'pageRankScore',
              maxIterations: 20, dampingFactor: 0.85
            })
        """)

        # Louvain — community / fraud ring detection
        s.run("""
            CALL gds.louvain.write('studentFraud', {
              writeProperty: 'communityId'
            })
        """)

        # WCC — connected components
        s.run("""
            CALL gds.wcc.write('studentFraud', {
              writeProperty: 'wccId'
            })
        """)

        # Composite fraud score on Student nodes
        s.run("""
            MATCH (s:Student)
            OPTIONAL MATCH (s)-[:HAS_EMAIL|HAS_PHONE|HAS_SSN|HAS_ADDRESS|USED_IP]->(shared)
                    <-[:HAS_EMAIL|HAS_PHONE|HAS_SSN|HAS_ADDRESS|USED_IP]-(other:Student)
            WHERE other.id <> s.id
            WITH s, COUNT(DISTINCT other) AS sharedWith
            SET s.graphFraudScore = toInteger(
              coalesce(s.pageRankScore, 0) * 30 +
              sharedWith * 20 +
              CASE WHEN s.fraud_ring_flag = 'true'  THEN 25 ELSE 0 END +
              CASE WHEN s.ip_vpn = 'true'           THEN 5  ELSE 0 END +
              CASE WHEN s.ip_tor = 'true'           THEN 10 ELSE 0 END +
              CASE WHEN s.disposable_email = 'true' THEN 5  ELSE 0 END +
              CASE WHEN s.fraud_rating IN ['high','very_high'] THEN 15 ELSE 0 END
            )
        """)
        log.info("GDS algorithms complete")