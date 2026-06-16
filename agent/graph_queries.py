from neo4j import GraphDatabase
import os
from dotenv import load_dotenv

load_dotenv()

driver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
)

def get_high_risk_students(limit=20):
    with driver.session() as s:
        result = s.run("""
            MATCH (st:Student)
            WHERE st.graphFraudScore IS NOT NULL
            RETURN st.id AS id, st.name AS name,
                   st.graphFraudScore AS score,
                   st.fraud_rating AS rating,
                   st.fraud_ring_flag AS ring,
                   st.fraud_desc AS desc,
                   st.communityId AS community,
                   st.ip_vpn AS vpn, st.ip_tor AS tor
            ORDER BY st.graphFraudScore DESC
            LIMIT $limit
        """, limit=limit)
        return [dict(r) for r in result]

def get_student_connections(student_id):
    with driver.session() as s:
        result = s.run("""
            MATCH (s:Student {id: $sid})
            OPTIONAL MATCH (s)-[:HAS_EMAIL]->(e:Email)
                    <-[:HAS_EMAIL]-(other1:Student)
            OPTIONAL MATCH (s)-[:HAS_PHONE]->(p:Phone)
                    <-[:HAS_PHONE]-(other2:Student)
            OPTIONAL MATCH (s)-[:USED_IP]->(i:IP)
                    <-[:USED_IP]-(other3:Student)
            OPTIONAL MATCH (s)-[:HAS_SSN]->(x:SSN)
                    <-[:HAS_SSN]-(other4:Student)
            OPTIONAL MATCH (s)-[:HAS_ADDRESS]->(a:Address)
                    <-[:HAS_ADDRESS]-(other5:Student)
            RETURN
              s.name AS student,
              s.graphFraudScore AS score,
              collect(DISTINCT {type:'email', id:other1.id, name:other1.name}) AS email_matches,
              collect(DISTINCT {type:'phone', id:other2.id, name:other2.name}) AS phone_matches,
              collect(DISTINCT {type:'ip',    id:other3.id, name:other3.name}) AS ip_matches,
              collect(DISTINCT {type:'ssn',   id:other4.id, name:other4.name}) AS ssn_matches,
              collect(DISTINCT {type:'addr',  id:other5.id, name:other5.name}) AS addr_matches
        """, sid=student_id)
        return [dict(r) for r in result]

def get_fraud_rings():
    with driver.session() as s:
        result = s.run("""
            MATCH (s:Student)
            WHERE s.communityId IS NOT NULL
            WITH s.communityId AS community, collect(s) AS members
            WHERE size(members) > 1
            AND any(m IN members WHERE m.graphFraudScore > 50)
            RETURN community,
                   size(members) AS size,
                   [m IN members | {id:m.id, name:m.name, score:m.graphFraudScore}]
                   AS students
            ORDER BY size DESC
            LIMIT 10
        """)
        return [dict(r) for r in result]

def get_shared_identity_stats():
    with driver.session() as s:
        result = s.run("""
            MATCH (e:Email)<-[:HAS_EMAIL]-(s:Student)
            WITH e, count(s) AS cnt WHERE cnt > 1
            RETURN 'email' AS type, count(e) AS shared_count,
                   max(cnt) AS max_users_sharing
            UNION
            MATCH (p:Phone)<-[:HAS_PHONE]-(s:Student)
            WITH p, count(s) AS cnt WHERE cnt > 1
            RETURN 'phone' AS type, count(p) AS shared_count,
                   max(cnt) AS max_users_sharing
            UNION
            MATCH (x:SSN)<-[:HAS_SSN]-(s:Student)
            WITH x, count(s) AS cnt WHERE cnt > 1
            RETURN 'ssn' AS type, count(x) AS shared_count,
                   max(cnt) AS max_users_sharing
            UNION
            MATCH (i:IP)<-[:USED_IP]-(s:Student)
            WITH i, count(s) AS cnt WHERE cnt > 2
            RETURN 'ip' AS type, count(i) AS shared_count,
                   max(cnt) AS max_users_sharing
        """)
        return [dict(r) for r in result]