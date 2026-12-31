import io
import sys
import unittest
from copy import deepcopy
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bson import ObjectId
from qdrant_client import models

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app import worker


class FakeCollection:
    def __init__(self, record):
        self.record = record

    def find_one(self, _query):
        self.last_query = _query
        return self.record

    def update_one(self, query, update, **_kwargs):
        self.last_options = _kwargs
        if self.record is None or any(
            self.record.get(key) != value
            for key, value in query.items()
            if not isinstance(value, dict)
        ):
            return SimpleNamespace(matched_count=0, modified_count=0)
        before = deepcopy(self.record)
        self.record.update(update.get("$set", {}))
        for key in update.get("$unset", {}):
            self.record.pop(key, None)
        return SimpleNamespace(
            matched_count=1,
            modified_count=int(self.record != before),
        )


class FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def start_transaction(self):
        return self


class FakeDatabase:
    def __init__(self, job, document):
        self.ingestion_jobs = FakeCollection(job)
        self.documents = FakeCollection(document)
        self.client = SimpleNamespace(start_session=FakeSession)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.job_id = ObjectId()
        self.document_id = ObjectId()
        self.job = {
            "_id": self.job_id,
            "document_id": self.document_id,
            "document_version": 1,
            "status": "processing",
            "stages": [
                {"name": name, "status": "pending", "duration_ms": None}
                for name in worker.STAGES
            ],
        }
        self.document = {
            "_id": self.document_id,
            "filename": "policy.txt",
            "file_type": "txt",
            "version": 1,
            "hub_scope": "personal",
            "owner_user_id": ObjectId(),
            "s3_bucket": "private-bucket",
            "s3_key": "documents/policy.txt",
            "upload_status": "uploaded",
            "ingestion_status": "queued",
        }
        self.database = FakeDatabase(self.job, self.document)
        self.qdrant = Mock()

    def _run(self, embed_side_effect=None):
        chunks = ["first policy chunk", "second policy chunk"]
        vectors = [[0.1] * 768 for _ in chunks]
        sparse_vector = models.SparseVector(indices=[1], values=[1.0])
        s3 = Mock()
        s3.get_object.return_value = {"Body": io.BytesIO(b"policy text")}
        self.qdrant.count.return_value = SimpleNamespace(count=len(chunks))
        patches = (
            patch.object(worker, "get_database", return_value=self.database),
            patch.object(worker, "get_s3_client", return_value=s3),
            patch.object(worker, "get_qdrant_client", return_value=self.qdrant),
            patch.object(worker, "_ensure_collection"),
            patch("backend.rag.fetch_files.read_document", return_value="policy text"),
            patch("backend.rag.embeddings.clean_and_split_paragraphs", return_value=chunks),
            patch(
                "backend.rag.embeddings.embed_chunks",
                return_value=vectors,
                side_effect=embed_side_effect,
            ),
            patch("backend.rag.store_embedding_to_db.to_sparse_vector", return_value=sparse_vector),
        )
        stack = ExitStack()
        for patcher in patches:
            stack.enter_context(patcher)
        return stack

    def test_worker_publishes_only_after_all_chunks_are_verified(self):
        with self._run():
            worker.process_job(self.job)

        self.assertEqual(self.database.documents.record["ingestion_status"], "indexed")
        self.assertTrue(self.database.documents.record["is_active"])
        self.assertEqual(self.database.documents.record["active_job_id"], self.job_id)
        self.assertEqual(self.database.ingestion_jobs.record["status"], "completed")
        self.assertEqual(self.database.ingestion_jobs.record["progress"], 100)
        self.assertTrue(
            all(stage["status"] == "completed" for stage in self.job["stages"])
        )
        self.qdrant.upsert.assert_called_once()
        payload = self.qdrant.upsert.call_args.kwargs["points"][0].payload
        self.assertEqual(payload["hub_scope"], "personal")
        self.assertEqual(payload["owner_user_id"], str(self.document["owner_user_id"]))

    def test_worker_failure_does_not_publish_partial_vectors(self):
        with self._run(embed_side_effect=RuntimeError("provider unavailable")):
            worker.process_job(self.job)

        self.assertEqual(self.database.documents.record["ingestion_status"], "failed")
        self.assertFalse(self.database.documents.record.get("is_active", False))
        self.assertEqual(self.database.ingestion_jobs.record["status"], "failed")
        self.assertEqual(
            self.database.ingestion_jobs.record["stages"][4]["status"],
            "failed",
        )
        self.qdrant.upsert.assert_not_called()
        self.qdrant.delete.assert_called_once()

    def test_worker_batches_qdrant_upserts(self):
        chunk_count = worker.QDRANT_UPSERT_BATCH_SIZE + 5
        chunks = [f"policy chunk {index}" for index in range(chunk_count)]
        vectors = [[0.1] * 768 for _ in chunks]
        sparse_vector = models.SparseVector(indices=[1], values=[1.0])
        s3 = Mock()
        s3.get_object.return_value = {"Body": io.BytesIO(b"policy text")}
        self.qdrant.count.return_value = SimpleNamespace(count=chunk_count)

        with (
            patch.object(worker, "get_database", return_value=self.database),
            patch.object(worker, "get_s3_client", return_value=s3),
            patch.object(worker, "get_qdrant_client", return_value=self.qdrant),
            patch.object(worker, "_ensure_collection"),
            patch("backend.rag.fetch_files.read_document", return_value="policy text"),
            patch("backend.rag.embeddings.clean_and_split_paragraphs", return_value=chunks),
            patch("backend.rag.embeddings.embed_chunks", return_value=vectors),
            patch("backend.rag.store_embedding_to_db.to_sparse_vector", return_value=sparse_vector),
        ):
            worker.process_job(self.job)

        self.assertEqual(self.qdrant.upsert.call_count, 2)
        self.assertEqual(
            [len(c.kwargs["points"]) for c in self.qdrant.upsert.call_args_list],
            [worker.QDRANT_UPSERT_BATCH_SIZE, 5],
        )
        self.assertEqual(self.database.documents.record["ingestion_status"], "indexed")


if __name__ == "__main__":
    unittest.main()
