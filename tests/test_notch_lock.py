"""Tests for Notch distributed lock."""

import pytest
import redis
import threading
import time

from src.life.notch.lock import NotchLock, NotchContext, LockError


@pytest.fixture
def redis_url():
    """Redis URL for testing."""
    return "redis://localhost:6379/0"


@pytest.fixture
def notch_lock(redis_url):
    """Create a NotchLock instance."""
    lock = NotchLock(redis_url, default_ttl_ms=5000)
    yield lock
    # Cleanup
    lock.redis.flushdb()


class TestNotchLock:
    """Tests for NotchLock class."""

    def test_claim_gene_success(self, notch_lock):
        """Test successfully claiming a gene."""
        success, lock_id = notch_lock.claim_gene("gene_test_001")

        assert success is True
        assert lock_id.startswith("lock_")
        assert notch_lock.is_locked("gene_test_001") is True

    def test_claim_gene_conflict(self, notch_lock):
        """Test claiming an already locked gene."""
        # First claim
        success1, lock_id1 = notch_lock.claim_gene("gene_conflict")
        assert success1 is True

        # Second claim should fail
        success2, lock_id2 = notch_lock.claim_gene("gene_conflict")
        assert success2 is False
        assert lock_id2 == ""

    def test_release_gene_success(self, notch_lock):
        """Test successfully releasing a gene lock."""
        success, lock_id = notch_lock.claim_gene("gene_release")
        assert success is True

        released = notch_lock.release_gene("gene_release", lock_id)
        assert released is True
        assert notch_lock.is_locked("gene_release") is False

    def test_release_gene_wrong_lock_id(self, notch_lock):
        """Test releasing with wrong lock ID."""
        success, lock_id = notch_lock.claim_gene("gene_wrong_lock")
        assert success is True

        # Try to release with wrong ID
        released = notch_lock.release_gene("gene_wrong_lock", "lock_wrong")
        assert released is False
        # Lock should still be held
        assert notch_lock.is_locked("gene_wrong_lock") is True

    def test_extend_gene_success(self, notch_lock):
        """Test extending a gene lock."""
        success, lock_id = notch_lock.claim_gene("gene_extend", ttl_ms=1000)
        assert success is True

        # Extend the lock
        extended = notch_lock.extend_gene("gene_extend", lock_id, ttl_ms=5000)
        assert extended is True

    def test_extend_gene_wrong_lock_id(self, notch_lock):
        """Test extending with wrong lock ID."""
        success, lock_id = notch_lock.claim_gene("gene_wrong_extend")
        assert success is True

        # Try to extend with wrong ID
        extended = notch_lock.extend_gene("gene_wrong_extend", "lock_wrong")
        assert extended is False

    def test_get_lock_holder(self, notch_lock):
        """Test getting the lock holder."""
        success, lock_id = notch_lock.claim_gene("gene_holder")
        assert success is True

        holder = notch_lock.get_lock_holder("gene_holder")
        assert holder == lock_id

    def test_force_release(self, notch_lock):
        """Test force releasing a lock."""
        success, lock_id = notch_lock.claim_gene("gene_force")
        assert success is True

        # Force release
        released = notch_lock.force_release("gene_force")
        assert released is True
        assert notch_lock.is_locked("gene_force") is False

    def test_custom_lock_id(self, notch_lock):
        """Test using a custom lock ID."""
        custom_id = "lock_custom_12345"
        success, lock_id = notch_lock.claim_gene("gene_custom", lock_id=custom_id)

        assert success is True
        assert lock_id == custom_id

    def test_custom_ttl(self, notch_lock):
        """Test using a custom TTL."""
        success, lock_id = notch_lock.claim_gene("gene_ttl", ttl_ms=100)
        assert success is True

        # Wait for TTL to expire
        time.sleep(0.15)

        # Lock should be released
        assert notch_lock.is_locked("gene_ttl") is False


class TestNotchContext:
    """Tests for NotchContext manager."""

    def test_context_manager_success(self, notch_lock):
        """Test successful context manager usage."""
        with NotchContext(notch_lock, "gene_context") as ctx:
            assert ctx.acquired is True
            assert ctx.lock_id is not None

        # Lock should be released after context
        assert notch_lock.is_locked("gene_context") is False

    def test_context_manager_conflict(self, notch_lock):
        """Test context manager with lock conflict."""
        # Pre-claim the gene
        notch_lock.claim_gene("gene_conflict_ctx")

        # Should raise LockError
        with pytest.raises(LockError):
            with NotchContext(notch_lock, "gene_conflict_ctx"):
                pass  # Should not reach here

    def test_context_manager_exception_releases_lock(self, notch_lock):
        """Test that lock is released even if exception occurs."""
        try:
            with NotchContext(notch_lock, "gene_exception"):
                raise ValueError("Test exception")
        except ValueError:
            pass

        # Lock should still be released
        assert notch_lock.is_locked("gene_exception") is False


class TestNotchConcurrency:
    """Concurrency tests for Notch lock."""

    def test_concurrent_claim_genes(self, notch_lock):
        """Test concurrent lock claims on the same gene."""
        results = {"success": 0, "failed": 0}
        lock_ids = []
        lock_ids_lock = threading.Lock()

        def try_claim():
            success, lock_id = notch_lock.claim_gene("gene_concurrent")
            with lock_ids_lock:
                if success:
                    results["success"] += 1
                    lock_ids.append(lock_id)
                else:
                    results["failed"] += 1

        # Start multiple threads
        threads = []
        for _ in range(5):
            t = threading.Thread(target=try_claim)
            threads.append(t)

        # Start all threads simultaneously
        for t in threads:
            t.start()

        # Wait for all threads to complete
        for t in threads:
            t.join()

        # Exactly one should succeed
        assert results["success"] == 1
        assert results["failed"] == 4
        assert len(lock_ids) == 1

    def test_concurrent_multiple_genes(self, notch_lock):
        """Test concurrent claims on different genes."""
        results = {}
        results_lock = threading.Lock()

        def try_claim_gene(gene_id):
            success, lock_id = notch_lock.claim_gene(gene_id)
            with results_lock:
                results[gene_id] = success

        # Claim different genes concurrently
        threads = []
        for i in range(5):
            t = threading.Thread(target=try_claim_gene, args=(f"gene_{i}",))
            threads.append(t)

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All should succeed since they're different genes
        assert all(results.values())
        assert len(results) == 5
