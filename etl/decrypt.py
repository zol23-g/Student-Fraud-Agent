# etl/decrypt.py
import mysql.connector
import os
import logging

log = logging.getLogger(__name__)

def decrypt_field(encrypted_b64: str, encryption_key: str, field_name: str = "?") -> str:
    if not encrypted_b64 or encrypted_b64.startswith(("[", "HEX:")):
        return encrypted_b64 or ""

    conn = mysql.connector.connect(
        host=os.getenv("MYSQL_HOST"), port=int(os.getenv("MYSQL_PORT", 3306)),
        user=os.getenv("MYSQL_USER"), password=os.getenv("MYSQL_PASSWORD"),
        database=os.getenv("MYSQL_DATABASE"),
    )
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT CONVERT(AES_DECRYPT(FROM_BASE64(%s), %s) USING utf8) AS v",
            (encrypted_b64, encryption_key),
        )
        row = cur.fetchone()
        result = str(row[0]) if row and row[0] else ""

        # Temporary debug — remove after verifying
        if result:
            log.info(f"[Decrypt] {field_name}: '{encrypted_b64[:20]}...' → '{result}'")
        else:
            log.warning(f"[Decrypt] {field_name}: FAILED for '{encrypted_b64[:20]}...'")

        return result
    except Exception as e:
        log.error(f"[Decrypt] {field_name}: ERROR {e}")
        return ""
    finally:
        conn.close()