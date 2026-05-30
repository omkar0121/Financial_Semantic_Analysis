import time
import sys
import os
import requests

BASE_URL = "http://127.0.0.1:8000"

def log_test(name, passed, details=""):
    status = "SUCCESS" if passed else "FAILED"
    print(f"[{status}] {name}")
    if details:
        print(f"   -> {details}")
    if not passed:
        sys.exit(1)

def run_tests():
    print("=== Starting E2E Verification Tests ===")

    # 1. Test Root
    try:
        r = requests.get(f"{BASE_URL}/")
        log_test("Root Endpoint Connectivity", r.status_code == 200, f"Response: {r.json()}")
    except requests.exceptions.ConnectionError:
        print("Error: Could not connect to FastAPI server. Ensure it is running on http://127.0.0.1:8000")
        sys.exit(1)

    # 2. Login as Seed Admin
    admin_login_data = {
        "email": "admin@financial.com",
        "password": "adminpassword123"
    }
    r = requests.post(f"{BASE_URL}/auth/login", json=admin_login_data)
    log_test("Login Seed Admin", r.status_code == 200)
    admin_token = r.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 3. Create Users (Analyst, Auditor, Client, Client Other)
    users = [
        {"email": "analyst@financial.com", "password": "analystpassword123", "company": "FinancialCorp"},
        {"email": "auditor@financial.com", "password": "auditorpassword123", "company": "FinancialCorp"},
        {"email": "client_tesla@financial.com", "password": "clientpassword123", "company": "Tesla"},
        {"email": "client_apple@financial.com", "password": "clientpassword123", "company": "Apple"},
    ]

    import sqlite3
    
    def get_user_id_from_db(email):
        db_path = "storage/financial_app.db"
        if not os.path.exists(db_path):
            return None
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else None

    for user in users:
        # Register user
        r = requests.post(f"{BASE_URL}/auth/register", json=user)
        # 201 Created or 400 if already exists (which is fine for repeat runs)
        is_ok = r.status_code in [201, 400]
        log_test(f"Register {user['email']}", is_ok, f"Status: {r.status_code}")

    # Fetch user IDs from the database
    analyst_id = get_user_id_from_db("analyst@financial.com")
    auditor_id = get_user_id_from_db("auditor@financial.com")
    client_tesla_id = get_user_id_from_db("client_tesla@financial.com")
    client_apple_id = get_user_id_from_db("client_apple@financial.com")

    # Assign Roles:
    # 1. Assign "Financial Analyst" to analyst
    if analyst_id:
        r = requests.post(f"{BASE_URL}/users/assign-role", json={"user_id": analyst_id, "role_name": "Financial Analyst"}, headers=admin_headers)
        log_test("Assign Analyst Role", r.status_code == 200)
    else:
        log_test("Assign Analyst Role", False, "Analyst ID not found in database")
    # 2. Assign "Auditor" to auditor
    if auditor_id:
        r = requests.post(f"{BASE_URL}/users/assign-role", json={"user_id": auditor_id, "role_name": "Auditor"}, headers=admin_headers)
        log_test("Assign Auditor Role", r.status_code == 200)
    # 3. Assign "Client" to client_tesla
    if client_tesla_id:
        r = requests.post(f"{BASE_URL}/users/assign-role", json={"user_id": client_tesla_id, "role_name": "Client"}, headers=admin_headers)
        log_test("Assign Client Tesla Role", r.status_code == 200)
    # 4. Assign "Client" to client_apple
    if client_apple_id:
        r = requests.post(f"{BASE_URL}/users/assign-role", json={"user_id": client_apple_id, "role_name": "Client"}, headers=admin_headers)
        log_test("Assign Client Apple Role", r.status_code == 200)

    # Login as Analyst
    r = requests.post(f"{BASE_URL}/auth/login", json={"email": "analyst@financial.com", "password": "analystpassword123"})
    analyst_token = r.json()["access_token"]
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}

    # 4. Upload Documents as Analyst
    # Document 1: Tesla Report
    tesla_content = (
        "Tesla Q1 2026 Financial Performance Report.\n"
        "Total revenue reached 25 billion dollars, a 20% year-over-year growth.\n"
        "However, financial risk has increased due to a high debt ratio of 1.5, which is above the industry average.\n"
        "Operational cash flows remain strong at 4 billion dollars, keeping liquidity risk low."
    )
    with open("temp_tesla.txt", "w", encoding="utf-8") as f:
        f.write(tesla_content)
        
    with open("temp_tesla.txt", "rb") as f:
        files = {"file": ("tesla_q1.txt", f, "text/plain")}
        data = {
            "title": "Tesla Q1 Earnings Report",
            "company_name": "Tesla",
            "document_type": "report"
        }
        r = requests.post(f"{BASE_URL}/documents/upload", data=data, files=files, headers=analyst_headers)
    
    log_test("Upload Tesla Doc", r.status_code == 201)
    tesla_doc_id = r.json()["id"]

    # Document 2: Apple Report
    apple_content = (
        "Apple Inc. Q1 2026 Earnings Statement.\n"
        "Revenue was recorded at 90 billion dollars, with operating margin steady at 38%.\n"
        "Apple holds 100 billion dollars in cash reserves, ensuring robust financial health.\n"
        "There is no major debt threat, and long-term liabilities are extremely well-managed."
    )
    with open("temp_apple.txt", "w", encoding="utf-8") as f:
        f.write(apple_content)

    with open("temp_apple.txt", "rb") as f:
        files = {"file": ("apple_q1.txt", f, "text/plain")}
        data = {
            "title": "Apple Q1 Revenue Statement",
            "company_name": "Apple",
            "document_type": "report"
        }
        r = requests.post(f"{BASE_URL}/documents/upload", data=data, files=files, headers=analyst_headers)
        
    log_test("Upload Apple Doc", r.status_code == 201)
    apple_doc_id = r.json()["id"]

    # Cleanup temp local files
    os.remove("temp_tesla.txt")
    os.remove("temp_apple.txt")

    # 5. Index Documents in Vector DB
    r = requests.post(f"{BASE_URL}/rag/index-document", json={"document_id": tesla_doc_id}, headers=analyst_headers)
    log_test("Index Tesla Chunks", r.status_code == 200, f"Chunks indexed: {r.json().get('chunks_created')}")

    r = requests.post(f"{BASE_URL}/rag/index-document", json={"document_id": apple_doc_id}, headers=analyst_headers)
    log_test("Index Apple Chunks", r.status_code == 200, f"Chunks indexed: {r.json().get('chunks_created')}")

    # 6. Test RBAC Access to Documents
    # Client Tesla tries to fetch all documents
    r = requests.post(f"{BASE_URL}/auth/login", json={"email": "client_tesla@financial.com", "password": "clientpassword123"})
    client_tesla_token = r.json()["access_token"]
    client_tesla_headers = {"Authorization": f"Bearer {client_tesla_token}"}

    r = requests.get(f"{BASE_URL}/documents", headers=client_tesla_headers)
    docs_returned = r.json()
    log_test(
        "Client Scoping - List Documents",
        len(docs_returned) == 1 and docs_returned[0]["company_name"] == "Tesla",
        f"Docs returned count: {len(docs_returned)}"
    )

    # Client Tesla tries to view Apple document details (Forbidden)
    r = requests.get(f"{BASE_URL}/documents/{apple_doc_id}", headers=client_tesla_headers)
    log_test("Client Isolation - Get Details (Apple)", r.status_code == 403)

    # Client Tesla tries to search documents (Metadata search)
    r = requests.get(f"{BASE_URL}/documents/search?company_name=Apple", headers=client_tesla_headers)
    # The search endpoint restricts company_name to Tesla for the Tesla Client
    log_test("Client Isolation - Metadata Search (Apple)", len(r.json()) == 0)

    # 7. Test RBAC semantic search
    # Tesla Client searches for general risk
    search_payload = {"query": "financial risk related to high debt ratio"}
    r = requests.post(f"{BASE_URL}/rag/search", json=search_payload, headers=client_tesla_headers)
    if r.status_code != 200:
        log_test("Client Semantic Search Scoping", False, f"Failed with status {r.status_code}: {r.text}")
    search_results = r.json()["results"]
    
    # Verify that only Tesla document chunks are in the search results
    only_tesla = all(res["company_name"] == "Tesla" for res in search_results)
    log_test("Client Semantic Search Scoping", only_tesla and len(search_results) > 0, f"Results: {[r['company_name'] for r in search_results]}")

    # 8. Test Reranking system relevance
    # Admin searches for high debt ratio
    r = requests.post(f"{BASE_URL}/rag/search", json=search_payload, headers=admin_headers)
    if r.status_code != 200:
        log_test("Admin Search Returned Results", False, f"Failed with status {r.status_code}: {r.text}")
    admin_results = r.json()["results"]
    log_test("Admin Search Returned Results", len(admin_results) > 0)
    
    # The top result should be the Tesla chunk discussing high debt ratio (score highest)
    top_result = admin_results[0]
    log_test(
        "Semantic Search Reranking Relevance",
        top_result["company_name"] == "Tesla" and "debt ratio" in top_result["chunk_text"].lower(),
        f"Top Result Chunks: {top_result['chunk_text']}"
    )

    # 9. Test Auditor permissions
    r = requests.post(f"{BASE_URL}/auth/login", json={"email": "auditor@financial.com", "password": "auditorpassword123"})
    auditor_token = r.json()["access_token"]
    auditor_headers = {"Authorization": f"Bearer {auditor_token}"}

    # Auditor should be able to view all documents
    r = requests.get(f"{BASE_URL}/documents", headers=auditor_headers)
    log_test("Auditor View All Documents", len(r.json()) == 2)

    # Auditor should NOT be allowed to upload documents
    with open("temp_audit.txt", "w", encoding="utf-8") as f:
        f.write("Audit log")
    with open("temp_audit.txt", "rb") as f:
        files = {"file": ("audit.txt", f, "text/plain")}
        data = {"title": "Audit log", "company_name": "Audit", "document_type": "report"}
        r = requests.post(f"{BASE_URL}/documents/upload", data=data, files=files, headers=auditor_headers)
    os.remove("temp_audit.txt")
    log_test("Auditor Blocked From Upload", r.status_code == 403)

    # 10. Test Context Retrieval
    r = requests.get(f"{BASE_URL}/rag/context/{tesla_doc_id}", headers=auditor_headers)
    log_test("Auditor Get Context", r.status_code == 200 and len(r.json()["chunks"]) > 0)

    # 11. Test Deletion (Only Admin)
    # Analyst tries to delete document (Forbidden)
    r = requests.delete(f"{BASE_URL}/documents/{tesla_doc_id}", headers=analyst_headers)
    log_test("Analyst Blocked From Deletion", r.status_code == 403)

    # Admin deletes document (Success)
    r = requests.delete(f"{BASE_URL}/documents/{tesla_doc_id}", headers=admin_headers)
    log_test("Admin Deletes Document", r.status_code == 200)

    # Verify database doesn't have it
    r = requests.get(f"{BASE_URL}/documents/{tesla_doc_id}", headers=admin_headers)
    log_test("Verify Document Deleted from DB", r.status_code == 404)

    # Verify vector search doesn't find it
    r = requests.post(f"{BASE_URL}/rag/search", json={"query": "debt ratio"}, headers=admin_headers)
    search_results_after = r.json()["results"]
    tesla_found = any(res["document_id"] == tesla_doc_id for res in search_results_after)
    log_test("Verify Embeddings Removed from Vector DB", not tesla_found)

    print("\n=== All E2E Verification Tests Completed Successfully! ===")

if __name__ == "__main__":
    run_tests()
