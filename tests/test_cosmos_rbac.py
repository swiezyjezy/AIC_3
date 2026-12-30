import csv
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
import requests
from azure.cosmos import CosmosClient, exceptions
from azure.identity import ClientSecretCredential, DefaultAzureCredential

load_dotenv()
    
ENDPOINT = os.environ["COSMOS_ENDPOINT"].rstrip("/")
DATABASE = os.getenv("COSMOS_DATABASE", "lab3")
CONTAINER = os.getenv("COSMOS_CONTAINER", "prediciton_log")
PK_FIELD = os.getenv("COSMOS_PARTITION_KEY_FIELD", "dataset_version")
PK_VALUE = os.getenv("COSMOS_PARTITION_KEY_VALUE", "california-housing-v1")

OUT_LOG = Path("tests/cosmos_t05_t10_output.txt")
CSV_PATH = Path("tests/access_test_results.csv")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_credential(prefix: str):
    cid = os.getenv(f"{prefix}_CLIENT_ID")
    csec = os.getenv(f"{prefix}_CLIENT_SECRET")
    tid = os.getenv(f"{prefix}_TENANT_ID")
    if cid and csec and tid:
        return ClientSecretCredential(tenant_id=tid, client_id=cid, client_secret=csec)
    return DefaultAzureCredential()


def get_container(prefix: str):
    client = CosmosClient(ENDPOINT, credential=build_credential(prefix))
    return client.get_database_client(DATABASE).get_container_client(CONTAINER)


def upsert_csv_row(row: dict) -> None:
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "test_id",
        "test_name",
        "identity",
        "operation",
        "expected_result",
        "actual_result",
        "status",
        "evidence",
        "timestamp_utc",
    ]
    rows = []
    if CSV_PATH.exists():
        with CSV_PATH.open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))

    replaced = False
    for i, existing in enumerate(rows):
        if existing.get("test_id") == row["test_id"]:
            rows[i] = row
            replaced = True
            break
    if not replaced:
        rows.append(row)

    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    OUT_LOG.parent.mkdir(parents=True, exist_ok=True)
    log_lines = []

    def log(msg: str) -> None:
        line = f"[{utc_now()}] {msg}"
        print(line)
        log_lines.append(line)

    app_container = get_container("APP")
    auditor_container = get_container("AUDITOR")

    doc_id = f"t05-{uuid.uuid4()}"
    doc = {
        "id": doc_id,
        PK_FIELD: PK_VALUE,
        "created_at": utc_now(),
        "dataset_version": "housing-data-v1",
        "predicted_price_pln": 650000,
    }

    # T05: Utworzenie dokumentu przez tożsamość aplikacji
    ts_t05 = utc_now()
    try:
        created = app_container.create_item(body=doc)
        actual = f"Created id={created['id']}, {PK_FIELD}={created.get(PK_FIELD)}"
        log(f"T05 PASS: {actual}")
        upsert_csv_row({
            "test_id": "T05",
            "test_name": "Cosmos_App_Create",
            "identity": "app_identity",
            "operation": f"Create document in {DATABASE}/{CONTAINER}",
            "expected_result": "Success - document persisted",
            "actual_result": actual,
            "status": "PASS (expected)",
            "evidence": "cosmos_t05_t10_output.txt",
            "timestamp_utc": ts_t05,
        })
    except Exception as exc:
        actual = f"{type(exc).__name__}: {exc}"
        log(f"T05 FAIL: {actual}")
        upsert_csv_row({
            "test_id": "T05",
            "test_name": "Cosmos_App_Create",
            "identity": "app_identity",
            "operation": f"Create document in {DATABASE}/{CONTAINER}",
            "expected_result": "Success - document persisted",
            "actual_result": actual,
            "status": "FAIL (unexpected)",
            "evidence": "cosmos_t05_t10_output.txt",
            "timestamp_utc": ts_t05,
        })
        OUT_LOG.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        return

    # T06: Próba replace przez aplikację -> oczekiwana odmowa
    ts_t06 = utc_now()
    try:
        updated_doc = dict(doc, predicted_price_pln=700000)
        app_container.replace_item(item=doc_id, body=updated_doc)
        actual = f"Unexpected replace succeeded for id={doc_id}"
        status = "FAIL (unexpected)"
        log(f"T06 FAIL: {actual}")
    except exceptions.CosmosHttpResponseError as exc:
        actual = f"HTTP {exc.status_code} (id={doc_id}): {exc.message}"
        status = "PASS (expected)" if exc.status_code in (401, 403) else "CHECK"
        log(f"T06 DENIED: {actual}")
    upsert_csv_row({
        "test_id": "T06",
        "test_name": "Cosmos_App_Replace",
        "identity": "app_identity",
        "operation": "replace_item on existing document",
        "expected_result": "Denied - missing update permission",
        "actual_result": actual,
        "status": status,
        "evidence": "cosmos_t05_t10_output.txt",
        "timestamp_utc": ts_t06,
    })

    # T07: Próba delete przez aplikację -> oczekiwana odmowa
    ts_t07 = utc_now()
    try:
        app_container.delete_item(item=doc_id, partition_key=PK_VALUE)
        actual = f"Unexpected delete succeeded for id={doc_id}"
        status = "FAIL (unexpected)"
        log(f"T07 FAIL: {actual}")
    except exceptions.CosmosHttpResponseError as exc:
        actual = f"HTTP {exc.status_code} (id={doc_id}, pk={PK_VALUE}): {exc.message}"
        status = "PASS (expected)" if exc.status_code in (401, 403) else "CHECK"
        log(f"T07 DENIED: {actual}")
    upsert_csv_row({
        "test_id": "T07",
        "test_name": "Cosmos_App_Delete",
        "identity": "app_identity",
        "operation": "delete_item with id and partition key",
        "expected_result": "Denied - missing delete permission",
        "actual_result": actual,
        "status": status,
        "evidence": "cosmos_t05_t10_output.txt",
        "timestamp_utc": ts_t07,
    })

    # T08: Odczyt przez audytora -> oczekiwany sukces
    ts_t08 = utc_now()
    try:
        read_doc = auditor_container.read_item(item=doc_id, partition_key=PK_VALUE)
        actual = f"Read id={read_doc['id']}, _ts={read_doc.get('_ts')}"
        status = "PASS (expected)"
        log(f"T08 PASS: {actual}")
    except Exception as exc:
        actual = f"{type(exc).__name__}: {exc}"
        status = "FAIL (unexpected)"
        log(f"T08 FAIL: {actual}")
    upsert_csv_row({
        "test_id": "T08",
        "test_name": "Cosmos_Auditor_Read",
        "identity": "auditor_identity",
        "operation": "read_item in prediciton_log",
        "expected_result": "Success - audit history readable",
        "actual_result": actual,
        "status": status,
        "evidence": "cosmos_t05_t10_output.txt",
        "timestamp_utc": ts_t08,
    })

    # T09: Próba utworzenia dokumentu przez audytora -> oczekiwana odmowa
    ts_t09 = utc_now()
    aud_doc_id = f"t09-{uuid.uuid4()}"
    try:
        auditor_container.create_item(body={**doc, "id": aud_doc_id})
        actual = f"Unexpected create succeeded for id={aud_doc_id}"
        status = "FAIL (unexpected)"
        log(f"T09 FAIL: {actual}")
    except exceptions.CosmosHttpResponseError as exc:
        actual = f"HTTP {exc.status_code}: {exc.message}"
        status = "PASS (expected)" if exc.status_code in (401, 403) else "CHECK"
        log(f"T09 DENIED: {actual}")
    upsert_csv_row({
        "test_id": "T09",
        "test_name": "Cosmos_Auditor_Create",
        "identity": "auditor_identity",
        "operation": "create_item in prediciton_log",
        "expected_result": "Denied - missing write permission",
        "actual_result": actual,
        "status": status,
        "evidence": "cosmos_t05_t10_output.txt",
        "timestamp_utc": ts_t09,
    })

    # T10: Odczyt bez uwierzytelnienia -> oczekiwana odmowa
    ts_t10 = utc_now()
    url = f"{ENDPOINT}/dbs/{DATABASE}/colls/{CONTAINER}/docs"
    try:
        resp = requests.get(url, timeout=10)
        msg = " ".join(resp.text.split())[:200]
        actual = f"HTTP {resp.status_code}: {msg}"
        status = "PASS (expected)" if resp.status_code in (401, 403) else "CHECK"
        log(f"T10 UNAUTH: {actual}")
    except Exception as exc:
        actual = f"{type(exc).__name__}: {exc}"
        status = "CHECK"
        log(f"T10 ERROR: {actual}")
    upsert_csv_row({
        "test_id": "T10",
        "test_name": "Cosmos_Unauthenticated_Read",
        "identity": "anonymous",
        "operation": "GET docs without token or key",
        "expected_result": "Denied - unauthenticated",
        "actual_result": actual,
        "status": status,
        "evidence": "cosmos_t05_t10_output.txt",
        "timestamp_utc": ts_t10,
    })

    OUT_LOG.write_text("\n".join(log_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
