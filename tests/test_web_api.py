import re
import sys
import unittest
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from zipfile import ZipFile

from fastapi import HTTPException
from fastapi.testclient import TestClient
from bson import ObjectId

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import backend.app.main as web
from backend.app.api import account_approvals as approval_routes
from backend.app.api import auth as auth_routes
from backend.app.api import chat as chat_routes
from backend.app.api import documents as document_routes
from backend.app.api import feedback as feedback_routes
from backend.app.api import health as health_routes
from backend.app.api import ingestion as ingestion_routes
from backend.app.dependencies import current_user
from backend.app.schemas import LoginRequest
from backend.app.security import create_access_token, hash_password, verify_password


class FakeCollection:
    def __init__(self, user=None, results=None):
        self.user = user
        self.results = results or []
        self.updated = None
        self.inserted = None

    def find_one(self, query=None, projection=None):
        self.last_query = (query, projection)
        if self.user is not None:
            return self.user
        return next((item for item in self.results if matches_query(item, query or {})), None)

    def insert_one(self, document):
        self.inserted = document
        return Mock(inserted_id=document.get("_id"))

    def update_one(self, filter_query, update):
        self.updated = (filter_query, update)
        return Mock(modified_count=1)

    def find(self, query=None, projection=None):
        self.last_query = (query, projection)
        return FakeCursor(
            [item for item in self.results if matches_query(item, query or {})]
        )


class FakeCursor:
    def __init__(self, results):
        self.results = results

    def sort(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def __iter__(self):
        return iter(self.results)


class FakeDatabase:
    def __init__(self, user=None, documents=None):
        self.users = FakeCollection(user=user)
        self.documents = FakeCollection(results=documents)
        self.chat_feedback = FakeCollection()


def matches_query(document, query):
    for key, expected in query.items():
        if key == "$and":
            if not all(matches_query(document, part) for part in expected):
                return False
        elif key == "$or":
            if not any(matches_query(document, part) for part in expected):
                return False
        elif isinstance(expected, dict) and "$exists" in expected:
            if (key in document) != expected["$exists"]:
                return False
        elif isinstance(expected, dict) and "$ne" in expected:
            if document.get(key) == expected["$ne"]:
                return False
        elif isinstance(expected, dict) and "$in" in expected:
            if document.get(key) not in expected["$in"]:
                return False
        elif isinstance(expected, dict) and "$regex" in expected:
            if not re.match(expected["$regex"], document.get(key, "")):
                return False
        elif document.get(key) != expected:
            return False
    return True


class WebApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(web.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def tearDown(self):
        web.app.dependency_overrides.clear()

    def test_password_hash_verifies_only_the_original_password(self):
        password_hash = hash_password("a-long-password-for-tests")

        self.assertTrue(verify_password("a-long-password-for-tests", password_hash))
        self.assertFalse(verify_password("incorrect-password", password_hash))

    def test_filename_validation_removes_client_supplied_path(self):
        self.assertEqual(document_routes.safe_filename(r"..\private\handbook.TXT"), "handbook.TXT")

    def test_upload_validation_rejects_bad_docx_and_binary_text(self):
        with self.assertRaisesRegex(HTTPException, "DOCX file is invalid"):
            document_routes.validate_document("bad.docx", b"not a zip file")
        with self.assertRaisesRegex(HTTPException, "binary data"):
            document_routes.validate_document("bad.txt", b"policy\x00data")

    def test_employee_document_list_is_scoped_to_the_selected_hub(self):
        employee_id = ObjectId()
        employee = {
            "_id": employee_id,
            "name": "Employee",
            "email": "employee@example.test",
            "role": "employee",
        }
        uploaded_at = datetime.now(timezone.utc)
        documents = [
            {
                "_id": ObjectId(),
                "filename": "private.txt",
                "file_type": "txt",
                "file_size_bytes": 10,
                "upload_status": "uploaded",
                "ingestion_status": "pending",
                "version": 1,
                "uploaded_at": uploaded_at,
                "hub_scope": "personal",
                "owner_user_id": employee_id,
            },
            {
                "_id": ObjectId(),
                "filename": "another-users.txt",
                "file_type": "txt",
                "file_size_bytes": 10,
                "upload_status": "uploaded",
                "ingestion_status": "pending",
                "version": 1,
                "uploaded_at": uploaded_at,
                "hub_scope": "personal",
                "owner_user_id": ObjectId(),
            },
            {
                "_id": ObjectId(),
                "filename": "university.txt",
                "file_type": "txt",
                "file_size_bytes": 10,
                "upload_status": "uploaded",
                "ingestion_status": "pending",
                "version": 1,
                "uploaded_at": uploaded_at,
                "hub_scope": "university",
                "owner_user_id": None,
                "s3_key": "university-data-hub/campus.pdf",
            },
            {
                "_id": ObjectId(),
                "filename": "old-university.txt",
                "file_type": "txt",
                "file_size_bytes": 10,
                "upload_status": "uploaded",
                "ingestion_status": "pending",
                "version": 1,
                "uploaded_at": uploaded_at,
                "hub_scope": "university",
                "owner_user_id": None,
                "s3_key": "university/documents/old/v1/old-university.txt",
            },
        ]
        database = FakeDatabase(documents=documents)
        web.app.dependency_overrides[current_user] = lambda: employee

        with patch.object(document_routes, "get_database", return_value=database):
            personal = self.client.get("/api/v1/documents?hub=personal")
            university = self.client.get("/api/v1/documents?hub=university")

        self.assertEqual(personal.status_code, 200)
        self.assertEqual([doc["filename"] for doc in personal.json()["documents"]], ["private.txt"])
        self.assertEqual(university.status_code, 200)
        self.assertEqual(
            [doc["filename"] for doc in university.json()["documents"]],
            ["university.txt"],
        )

    def test_employee_cannot_delete_another_users_personal_document(self):
        employee = {
            "_id": ObjectId(),
            "name": "Employee",
            "email": "employee@example.test",
            "role": "employee",
        }
        document_id = ObjectId()
        database = FakeDatabase(
            documents=[
                {
                    "_id": document_id,
                    "hub_scope": "personal",
                    "owner_user_id": ObjectId(),
                }
            ]
        )
        web.app.dependency_overrides[current_user] = lambda: employee

        with patch.object(document_routes, "get_database", return_value=database):
            response = self.client.delete(f"/api/v1/documents/{document_id}")

        self.assertEqual(response.status_code, 404)

    def test_employee_uploads_private_documents_under_user_s3_prefix(self):
        employee = {
            "_id": ObjectId(),
            "name": "Employee",
            "email": "employee@example.test",
            "role": "employee",
        }
        database = FakeDatabase()
        s3 = Mock()
        settings = SimpleNamespace(s3_bucket="shared-test-bucket", max_upload_bytes=1024)
        web.app.dependency_overrides[current_user] = lambda: employee

        with (
            patch.object(document_routes, "get_settings", return_value=settings),
            patch.object(document_routes, "get_database", return_value=database),
            patch.object(document_routes, "get_s3_client", return_value=s3),
        ):
            response = self.client.post(
                "/api/v1/documents/upload",
                files={"file": ("notes.txt", b"Study notes", "text/plain")},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(database.documents.inserted["uploaded_by"], employee["_id"])
        self.assertEqual(database.documents.inserted["hub_scope"], "personal")
        self.assertEqual(database.documents.inserted["owner_user_id"], employee["_id"])
        self.assertTrue(database.documents.inserted["s3_key"].startswith(f"users/{employee['_id']}/"))
        self.assertEqual(len(database.documents.inserted["s3_key"].split("/")), 3)
        self.assertNotIn("/documents/", database.documents.inserted["s3_key"])
        self.assertEqual(database.documents.inserted["s3_bucket"], "shared-test-bucket")
        s3.put_object.assert_called_once()

    def test_employee_cannot_upload_to_university_corpus(self):
        employee = {
            "_id": ObjectId(),
            "name": "Employee",
            "email": "employee@example.test",
            "role": "employee",
        }
        web.app.dependency_overrides[current_user] = lambda: employee

        response = self.client.post(
            "/api/v1/documents/upload?hub=university",
            files={"file": ("notes.txt", b"Study notes", "text/plain")},
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_docx_upload_uses_flat_university_data_hub_prefix(self):
        admin = {
            "_id": ObjectId(),
            "name": "Admin",
            "email": "admin@example.com",
            "role": "admin",
        }
        docx = BytesIO()
        with ZipFile(docx, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", "<document/>")
        database = FakeDatabase()
        s3 = Mock()
        settings = SimpleNamespace(s3_bucket="company-knowledge-bases", max_upload_bytes=1024)
        web.app.dependency_overrides[current_user] = lambda: admin

        with (
            patch.object(document_routes, "get_settings", return_value=settings),
            patch.object(document_routes, "get_database", return_value=database),
            patch.object(document_routes, "get_s3_client", return_value=s3),
        ):
            response = self.client.post(
                "/api/v1/documents/upload?hub=university",
                files={
                    "file": (
                        "campus-policy.docx",
                        docx.getvalue(),
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(database.documents.inserted["s3_bucket"], "company-knowledge-bases")
        self.assertTrue(database.documents.inserted["s3_key"].startswith("university-data-hub/"))
        self.assertEqual(len(database.documents.inserted["s3_key"].split("/")), 2)
        s3.put_object.assert_called_once()

    def test_ingestion_start_is_owner_scoped_and_university_admin_only(self):
        employee_id = ObjectId()
        document = {
            "_id": ObjectId(),
            "hub_scope": "personal",
            "owner_user_id": ObjectId(),
            "upload_status": "uploaded",
            "ingestion_status": "pending",
        }
        database = FakeDatabase(documents=[document])
        employee = {
            "_id": employee_id,
            "name": "Employee",
            "email": "employee@example.test",
            "role": "employee",
        }
        web.app.dependency_overrides[current_user] = lambda: employee

        with patch.object(ingestion_routes, "get_database", return_value=database):
            unauthorized = self.client.post(
                "/api/v1/ingestion/start",
                json={"document_id": str(document["_id"]), "hub": "personal"},
            )
        self.assertEqual(unauthorized.status_code, 409)

        document["owner_user_id"] = employee_id
        job = {"_id": ObjectId()}
        with (
            patch.object(ingestion_routes, "get_database", return_value=database),
            patch.object(ingestion_routes, "enqueue_ingestion", return_value=job) as enqueue,
            patch.object(ingestion_routes, "job_response", return_value={"job_id": "queued"}),
        ):
            authorized = self.client.post(
                "/api/v1/ingestion/start",
                json={"document_id": str(document["_id"]), "hub": "personal"},
            )
            university = self.client.post(
                "/api/v1/ingestion/start",
                json={"document_id": str(document["_id"]), "hub": "university"},
            )

        self.assertEqual(authorized.status_code, 202)
        enqueue.assert_called_once_with(document, employee_id)
        self.assertEqual(university.status_code, 403)

    def test_browser_mutations_reject_untrusted_origins(self):
        response = self.client.post(
            "/api/v1/auth/login",
            headers={"Origin": "https://attacker.example"},
            json={"email": "admin@example.test", "password": "irrelevant"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "forbidden")

    def test_signed_session_can_reach_health_during_mongodb_outage(self):
        settings = SimpleNamespace(jwt_secret="s" * 40, jwt_expiry_minutes=60)
        with patch("backend.app.security.get_settings", return_value=settings):
            token = create_access_token(
                str(ObjectId()),
                "admin",
                "Workspace Admin",
                "admin@example.test",
            )
            self.client.cookies.set("rag_session", token)
            health_settings = SimpleNamespace(
                s3_bucket="",
                qdrant_collection="company_knowledge_base",
            )

            def fake_probe(name, _check):
                return {
                    "name": name,
                    "status": "unhealthy" if name == "mongodb" else "healthy",
                }

            with (
                patch.object(health_routes, "get_settings", return_value=health_settings),
                patch.object(health_routes, "_run_probe", side_effect=fake_probe),
            ):
                response = self.client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "degraded")
        mongodb = next(
            service for service in response.json()["services"] if service["name"] == "mongodb"
        )
        self.assertEqual(mongodb["status"], "unhealthy")

    def test_login_normalizes_email_and_sets_http_only_cookie(self):
        user = {
            "_id": "user-id",
            "name": "Admin",
            "email": "admin@example.com",
            "password_hash": "hashed",
            "role": "admin",
            "is_active": True,
        }
        database = FakeDatabase(user=user)
        with (
            patch.object(auth_routes, "get_database", return_value=database),
            patch.object(auth_routes, "verify_password", return_value=True),
            patch.object(auth_routes, "create_access_token", return_value="signed-token"),
        ):
            response = self.client.post(
                "/api/v1/auth/login",
                json={"email": "  ADMIN@example.com ", "password": "valid-password"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["role"], "admin")
        self.assertIn("httponly", response.headers["set-cookie"].casefold())
        self.assertEqual(database.users.updated[0], {"_id": "user-id"})

    def test_login_and_signup_reject_invalid_email_addresses(self):
        login_response = self.client.post(
            "/api/v1/auth/login",
            json={"email": "not-an-email", "password": "password"},
        )
        signup_response = self.client.post(
            "/api/v1/auth/signup",
            json={
                "name": "Maya Patel",
                "email": "not-an-email",
                "password": "long-enough-password",
                "account_type": "student",
                "student_id": "STU-2026-0412",
            },
        )

        self.assertEqual(login_response.status_code, 422)
        self.assertEqual(signup_response.status_code, 422)
        self.assertEqual(
            login_response.json()["error"]["message"],
            "Enter a valid email address.",
        )
        self.assertEqual(
            signup_response.json()["error"]["message"],
            "Enter a valid email address.",
        )

    def test_login_rejects_a_role_that_does_not_match_the_account(self):
        user = {
            "_id": "user-id",
            "name": "Admin",
            "email": "admin@example.com",
            "password_hash": "hashed",
            "role": "admin",
            "is_active": True,
        }
        database = FakeDatabase(user=user)
        with (
            patch.object(auth_routes, "get_database", return_value=database),
            patch.object(auth_routes, "verify_password", return_value=True),
            patch.object(auth_routes, "create_access_token") as create_access_token,
        ):
            with self.assertRaises(HTTPException) as error:
                auth_routes.login(
                    LoginRequest(
                        email="admin@example.com",
                        password="valid-password",
                        role="employee",
                    )
                )

        self.assertEqual(error.exception.status_code, 401)
        self.assertEqual(error.exception.detail, "Account does not match the selected role.")
        create_access_token.assert_not_called()
        self.assertIsNone(database.users.updated)

    def test_employee_cannot_sign_in_through_the_admin_tab(self):
        user = {
            "_id": "employee-id",
            "name": "Employee",
            "email": "employee@example.com",
            "password_hash": "hashed",
            "role": "employee",
            "is_active": True,
        }
        database = FakeDatabase(user=user)
        with (
            patch.object(auth_routes, "get_database", return_value=database),
            patch.object(auth_routes, "verify_password", return_value=True),
            patch.object(auth_routes, "create_access_token") as create_access_token,
        ):
            with self.assertRaises(HTTPException) as error:
                auth_routes.login(
                    LoginRequest(
                        email="employee@example.com",
                        password="valid-password",
                        role="admin",
                    )
                )

        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(
            error.exception.detail,
            "You are not authorised admin kindly check with the support team",
        )
        create_access_token.assert_not_called()
        self.assertIsNone(database.users.updated)

    def test_teacher_signup_is_stored_as_an_inactive_hashed_account(self):
        request_id = ObjectId()
        users = Mock()
        users.find_one.return_value = None
        users.insert_one.return_value = SimpleNamespace(inserted_id=request_id)
        database = SimpleNamespace(users=users)
        with (
            patch.object(auth_routes, "get_database", return_value=database),
            patch.object(auth_routes, "hash_password", return_value="hashed-password"),
        ):
            response = self.client.post(
                "/api/v1/auth/signup",
                json={
                    "name": " Dr. Rohan Verma ",
                    "email": " ROHAN@example.com ",
                    "password": "long-enough-password",
                    "account_type": "teacher",
                    "teacher_id": " TCH-1084 ",
                },
            )

        stored_user = users.insert_one.call_args.args[0]
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["request_id"], str(request_id))
        self.assertEqual(stored_user["email"], "rohan@example.com")
        self.assertEqual(stored_user["teacher_id"], "TCH-1084")
        self.assertNotIn("student_id", stored_user)
        self.assertEqual(stored_user["password_hash"], "hashed-password")
        self.assertNotIn("password", stored_user)
        self.assertEqual(stored_user["approval_status"], "pending")
        self.assertFalse(stored_user["is_active"])

    def test_student_signup_stores_only_the_student_id(self):
        users = Mock()
        users.find_one.return_value = None
        users.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        database = SimpleNamespace(users=users)
        with (
            patch.object(auth_routes, "get_database", return_value=database),
            patch.object(auth_routes, "hash_password", return_value="hashed-password"),
        ):
            response = self.client.post(
                "/api/v1/auth/signup",
                json={
                    "name": "Maya Patel",
                    "email": "maya@example.com",
                    "password": "long-enough-password",
                    "account_type": "student",
                    "student_id": "STU-2026-0412",
                },
            )

        self.assertEqual(response.status_code, 202)
        stored_user = users.insert_one.call_args.args[0]
        self.assertEqual(stored_user["student_id"], "STU-2026-0412")
        self.assertNotIn("teacher_id", stored_user)

    def test_approving_an_account_activates_the_pending_user(self):
        request_id = ObjectId()
        admin_id = ObjectId()
        pending_user = {
            "_id": request_id,
            "name": "Maya Patel",
            "email": "maya@example.test",
            "role": "employee",
            "account_type": "student",
            "student_id": "STU-2026-0412",
            "approval_status": "pending",
            "is_active": False,
            "created_at": datetime.now(timezone.utc),
        }
        users = Mock()
        users.find_one.return_value = pending_user
        users.update_one.return_value = SimpleNamespace(matched_count=1)
        database = SimpleNamespace(users=users)
        with patch.object(approval_routes, "get_database", return_value=database):
            response = approval_routes.approve_account_request(
                str(request_id),
                {"_id": admin_id},
            )

        update = users.update_one.call_args.args[1]["$set"]
        self.assertEqual(update["approval_status"], "approved")
        self.assertTrue(update["is_active"])
        self.assertEqual(update["approved_by"], admin_id)
        self.assertEqual(response["request"]["status"], "approved")
        self.assertEqual(response["request"]["student_id"], "STU-2026-0412")

    def test_denied_request_remains_inactive(self):
        request_id = ObjectId()
        denied_user = {
            "_id": request_id,
            "name": "Maya Patel",
            "email": "maya@example.test",
            "role": "employee",
            "account_type": "student",
            "student_id": "STU-2026-0412",
            "approval_status": "pending",
            "is_active": False,
            "created_at": datetime.now(timezone.utc),
        }
        users = Mock()
        users.find_one.return_value = denied_user
        users.update_one.return_value = SimpleNamespace(matched_count=1)
        database = SimpleNamespace(users=users)
        with patch.object(approval_routes, "get_database", return_value=database):
            response = approval_routes.deny_account_request(
                str(request_id),
                {"_id": ObjectId()},
            )

        changes = users.update_one.call_args.args[1]["$set"]
        self.assertEqual(changes["approval_status"], "denied")
        self.assertFalse(changes["is_active"])
        self.assertEqual(response["request"]["status"], "denied")

    def test_account_approval_list_is_admin_only_and_hides_password_hashes(self):
        approval = {
            "_id": ObjectId(),
            "name": "Maya Patel",
            "email": "maya@example.test",
            "account_type": "student",
            "student_id": "STU-2026-0412",
            "approval_status": "pending",
            "password_hash": "must-not-be-returned",
            "created_at": datetime.now(timezone.utc),
        }
        database = FakeDatabase()
        database.users.results = [approval]
        admin = {"_id": ObjectId(), "role": "admin"}
        with patch.object(approval_routes, "get_database", return_value=database):
            web.app.dependency_overrides[current_user] = lambda: admin
            response = self.client.get("/api/v1/account-approvals")

            self.assertEqual(response.status_code, 200)
            request = response.json()["requests"][0]
            self.assertEqual(request["student_id"], "STU-2026-0412")
            self.assertNotIn("password_hash", request)

            web.app.dependency_overrides[current_user] = lambda: {
                "_id": ObjectId(),
                "role": "employee",
            }
            denied = self.client.get("/api/v1/account-approvals")

        self.assertEqual(denied.status_code, 403)

    def test_chat_returns_explicit_fallback_without_published_documents(self):
        web.app.dependency_overrides[current_user] = lambda: {
            "_id": "employee-id",
            "role": "employee",
        }
        with patch.object(chat_routes, "get_database", return_value=FakeDatabase()):
            response = self.client.post(
                "/api/v1/chat",
                json={"question": "What is the leave policy?"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("do not contain enough information", response.json()["answer"])
        self.assertEqual(response.json()["sources"], [])

    def test_chat_returns_only_sources_referenced_by_valid_citations(self):
        document_id = ObjectId()
        document = {
            "_id": document_id,
            "filename": "Employee_Handbook.docx",
            "version": 1,
            "active_job_id": ObjectId(),
            "uploaded_by": "employee-id",
            "is_active": True,
            "ingestion_status": "indexed",
        }
        point = SimpleNamespace(
            id="chunk-1",
            payload={
                "document_id": str(document_id),
                "chunk_index": 0,
                "text": "Eligible employees receive 16 weeks of leave.",
            },
            score=0.9,
        )
        qdrant = Mock()
        qdrant.query_points.return_value = SimpleNamespace(points=[point])
        web.app.dependency_overrides[current_user] = lambda: {
            "_id": "employee-id",
            "role": "employee",
        }
        with (
            patch.object(chat_routes, "get_database", return_value=FakeDatabase(documents=[document])),
            patch.object(chat_routes, "get_qdrant_client", return_value=qdrant),
            patch("backend.rag.query_llm.query_llm", return_value="leave policy"),
            patch("backend.rag.embeddings.create_embedding", return_value=[0.1] * 768),
            patch("backend.rag.store_embedding_to_db.to_sparse_vector", return_value=object()),
            patch(
                "backend.rag.generate_user_response.call_llm",
                return_value="Eligible employees receive 16 weeks of leave [S1].",
            ),
        ):
            response = self.client.post(
                "/api/v1/chat",
                json={"question": "How much leave is available?"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["sources"],
            [
                {
                    "source_id": "S1",
                    "document_id": str(document_id),
                    "filename": "Employee_Handbook.docx",
                    "chunk_index": 0,
                }
            ],
        )

    def test_personal_chat_excludes_other_users_documents_and_vector_jobs(self):
        user_id = ObjectId()
        own_job_id = ObjectId()
        other_document_id = ObjectId()
        own_document = {
            "_id": ObjectId(),
            "filename": "own-notes.txt",
            "version": 1,
            "active_job_id": own_job_id,
            "hub_scope": "personal",
            "owner_user_id": user_id,
            "is_active": True,
            "ingestion_status": "indexed",
        }
        other_document = {
            "_id": other_document_id,
            "filename": "other-users-notes.txt",
            "version": 1,
            "active_job_id": ObjectId(),
            "hub_scope": "personal",
            "owner_user_id": ObjectId(),
            "is_active": True,
            "ingestion_status": "indexed",
        }
        other_point = SimpleNamespace(
            id="other-user-chunk",
            payload={
                "document_id": str(other_document_id),
                "chunk_index": 0,
                "text": "Private content from another account.",
            },
            score=0.9,
        )
        qdrant = Mock()
        qdrant.query_points.return_value = SimpleNamespace(points=[other_point])
        web.app.dependency_overrides[current_user] = lambda: {
            "_id": user_id,
            "role": "employee",
        }

        with (
            patch.object(
                chat_routes,
                "get_database",
                return_value=FakeDatabase(documents=[own_document, other_document]),
            ),
            patch.object(chat_routes, "get_qdrant_client", return_value=qdrant),
            patch("backend.rag.query_llm.query_llm", return_value="study notes"),
            patch("backend.rag.embeddings.create_embedding", return_value=[0.1] * 768),
            patch("backend.rag.store_embedding_to_db.to_sparse_vector", return_value=object()),
        ):
            response = self.client.post(
                "/api/v1/chat",
                json={"question": "What do my notes say?", "hub": "personal"},
            )

        self.assertIn("do not contain enough information", response.json()["answer"])
        self.assertEqual(response.json()["sources"], [])
        qdrant_filter = qdrant.query_points.call_args.kwargs["query_filter"]
        allowed_job_ids = qdrant_filter.must[0].match.any
        self.assertEqual(allowed_job_ids, [str(own_job_id)])

    def test_chat_abstains_when_the_answer_uses_an_unknown_source_id(self):
        document_id = ObjectId()
        document = {
            "_id": document_id,
            "filename": "Employee_Handbook.docx",
            "version": 1,
            "active_job_id": ObjectId(),
            "uploaded_by": "employee-id",
            "is_active": True,
            "ingestion_status": "indexed",
        }
        point = SimpleNamespace(
            id="chunk-1",
            payload={
                "document_id": str(document_id),
                "chunk_index": 0,
                "text": "Eligible employees receive 16 weeks of leave.",
            },
            score=0.9,
        )
        qdrant = Mock()
        qdrant.query_points.return_value = SimpleNamespace(points=[point])
        web.app.dependency_overrides[current_user] = lambda: {
            "_id": "employee-id",
            "role": "employee",
        }
        with (
            patch.object(chat_routes, "get_database", return_value=FakeDatabase(documents=[document])),
            patch.object(chat_routes, "get_qdrant_client", return_value=qdrant),
            patch("backend.rag.query_llm.query_llm", return_value="leave policy"),
            patch("backend.rag.embeddings.create_embedding", return_value=[0.1] * 768),
            patch("backend.rag.store_embedding_to_db.to_sparse_vector", return_value=object()),
            patch(
                "backend.rag.generate_user_response.call_llm",
                return_value="Employees receive 52 weeks of leave [S2].",
            ),
        ):
            response = self.client.post(
                "/api/v1/chat",
                json={"question": "How much leave is available?"},
            )

        self.assertIn("do not contain enough information", response.json()["answer"])
        self.assertEqual(response.json()["sources"], [])

    def test_feedback_stores_user_snapshot_and_respects_include_chat(self):
        database = FakeDatabase()
        user_id = ObjectId()
        user = {
            "_id": user_id,
            "name": "Rajan Gupta",
            "email": "rajan@example.test",
            "role": "employee",
        }
        sample_message = {
            "question": "What is the hostel deposit?",
            "answer": "INR 4,000 [S1]",
            "sources": [{"document_id": "doc-1", "filename": "fees.docx", "chunk_index": 2}],
        }
        with patch.object(feedback_routes, "get_database", return_value=database):
            web.app.dependency_overrides[current_user] = lambda: user
            response = self.client.post(
                "/api/v1/feedback",
                json={
                    "hub": "university",
                    "trigger": "clear_chat",
                    "rating": 4,
                    "tags": ["Accurate", "  "],
                    "comment": "  Helpful citations  ",
                    "message_count": 2,
                    "include_chat": True,
                    "messages": [sample_message],
                },
            )
            self.assertEqual(response.status_code, 201)
            stored = database.chat_feedback.inserted
            self.assertEqual(stored["user_id"], user_id)
            self.assertEqual(stored["user_name"], "Rajan Gupta")
            self.assertEqual(stored["user_email"], "rajan@example.test")
            self.assertEqual(stored["user_role"], "employee")
            self.assertEqual(stored["tags"], ["Accurate"])
            self.assertEqual(stored["comment"], "Helpful citations")
            self.assertEqual(len(stored["messages"]), 1)

            opt_out = self.client.post(
                "/api/v1/feedback",
                json={
                    "hub": "personal",
                    "trigger": "logout",
                    "rating": 2,
                    "tags": ["Missing detail"],
                    "message_count": 2,
                    "include_chat": False,
                    "messages": [sample_message],
                },
            )
            self.assertEqual(opt_out.status_code, 201)
            self.assertEqual(database.chat_feedback.inserted["messages"], [])

            invalid = self.client.post(
                "/api/v1/feedback",
                json={
                    "hub": "personal",
                    "trigger": "clear_chat",
                    "rating": 6,
                    "message_count": 2,
                },
            )
            self.assertEqual(invalid.status_code, 422)

    def test_feedback_requires_authentication(self):
        response = self.client.post(
            "/api/v1/feedback",
            json={
                "hub": "personal",
                "trigger": "clear_chat",
                "rating": 5,
                "message_count": 2,
            },
        )
        self.assertEqual(response.status_code, 401)

    def test_feedback_list_is_admin_only_and_returns_summary(self):
        now = datetime.now(timezone.utc)
        database = FakeDatabase()
        database.chat_feedback.results = [
            {
                "_id": ObjectId(),
                "user_id": ObjectId(),
                "user_name": "Rajan Gupta",
                "user_email": "rajan@example.test",
                "user_role": "employee",
                "hub_scope": "university",
                "trigger": "clear_chat",
                "rating": 2,
                "tags": ["Missing detail"],
                "comment": "Missed fee update.",
                "message_count": 2,
                "include_chat": True,
                "messages": [{"question": "Fee?", "answer": "Old fee", "sources": []}],
                "created_at": now,
            },
            {
                "_id": ObjectId(),
                "user_id": ObjectId(),
                "user_name": "Maya Patel",
                "user_email": "maya@example.test",
                "user_role": "employee",
                "hub_scope": "personal",
                "trigger": "logout",
                "rating": 5,
                "tags": ["Accurate", "Missing detail"],
                "comment": "Great!",
                "message_count": 4,
                "include_chat": False,
                "messages": [{"question": "Private", "answer": "Secret", "sources": []}],
                "created_at": now,
            },
        ]
        with patch.object(feedback_routes, "get_database", return_value=database):
            web.app.dependency_overrides[current_user] = lambda: {
                "_id": ObjectId(),
                "role": "employee",
            }
            denied = self.client.get("/api/v1/feedback")
            self.assertEqual(denied.status_code, 403)

            web.app.dependency_overrides[current_user] = lambda: {
                "_id": ObjectId(),
                "role": "admin",
            }
            allowed = self.client.get("/api/v1/feedback")
            self.assertEqual(allowed.status_code, 200)
            body = allowed.json()
            self.assertEqual(body["summary"]["total_count"], 2)
            self.assertEqual(body["summary"]["average_rating"], 3.5)
            self.assertEqual(body["summary"]["low_rating_count"], 1)
            self.assertEqual(body["summary"]["rating_breakdown"]["2"], 1)
            self.assertEqual(body["summary"]["rating_breakdown"]["5"], 1)
            self.assertEqual(body["summary"]["top_tags"][0]["tag"], "Missing detail")
            self.assertEqual(len(body["feedback"][0]["messages"]), 1)
            self.assertEqual(body["feedback"][1]["messages"], [])


if __name__ == "__main__":
    unittest.main()
