"""Notch signal module - Distributed locking for conflict prevention."""

import uuid
import redis
from typing import Optional
from datetime import datetime


class NotchLock:
    """
    Distributed lock implementation using Redis.

    Based on the Notch signaling pathway which prevents neighboring cells
    from adopting the same fate - here preventing concurrent agents from
    working on the same gene.

    Uses Lua scripts for atomic operations.
    """

    # Lua script for atomic lock acquisition
    # Returns 1 if lock acquired, 0 if already locked
    ACQUIRE_SCRIPT = """
    local key = KEYS[1]
    local lock_id = ARGV[1]
    local ttl = tonumber(ARGV[2])

    if redis.call('EXISTS', key) == 0 then
        redis.call('SET', key, lock_id, 'PX', ttl)
        return 1
    end
    return 0
    """

    # Lua script for atomic lock release
    # Only the lock holder can release
    RELEASE_SCRIPT = """
    local key = KEYS[1]
    local lock_id = ARGV[1]

    if redis.call('GET', key) == lock_id then
        redis.call('DEL', key)
        return 1
    end
    return 0
    """

    # Lua script for lock extension
    # Only the lock holder can extend
    EXTEND_SCRIPT = """
    local key = KEYS[1]
    local lock_id = ARGV[1]
    local ttl = tonumber(ARGV[2])

    if redis.call('GET', key) == lock_id then
        redis.call('PEXPIRE', key, ttl)
        return 1
    end
    return 0
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        default_ttl_ms: int = 30000,
    ):
        """
        Initialize Notch lock manager.

        Args:
            redis_url: Redis connection URL
            default_ttl_ms: Default lock TTL in milliseconds
        """
        self.redis = redis.from_url(redis_url)
        self.default_ttl_ms = default_ttl_ms
        self._key_prefix = "notch:lock"

        # Register Lua scripts
        self._acquire_script = self.redis.register_script(self.ACQUIRE_SCRIPT)
        self._release_script = self.redis.register_script(self.RELEASE_SCRIPT)
        self._extend_script = self.redis.register_script(self.EXTEND_SCRIPT)

    def claim_gene(
        self,
        gene_id: str,
        lock_id: Optional[str] = None,
        ttl_ms: Optional[int] = None,
    ) -> tuple[bool, str]:
        """
        Attempt to claim a gene for processing.

        Args:
            gene_id: The gene ID to lock
            lock_id: Optional lock ID (generated if not provided)
            ttl_ms: Optional TTL in milliseconds

        Returns:
            Tuple of (success, lock_id)
            - success: True if lock acquired, False otherwise
            - lock_id: The lock ID (use this for release/extend)
        """
        if lock_id is None:
            lock_id = f"lock_{uuid.uuid4().hex[:16]}"
        if ttl_ms is None:
            ttl_ms = self.default_ttl_ms

        key = f"{self._key_prefix}:{gene_id}"

        try:
            result = self._acquire_script(keys=[key], args=[lock_id, ttl_ms])
            return bool(result), lock_id
        except redis.exceptions.RedisError as e:
            # Log error but don't crash
            print(f"Notch lock acquisition error: {e}")
            return False, ""

    def release_gene(self, gene_id: str, lock_id: str) -> bool:
        """
        Release a gene lock.

        Args:
            gene_id: The gene ID to unlock
            lock_id: The lock ID from claim_gene()

        Returns:
            True if released successfully, False otherwise
        """
        key = f"{self._key_prefix}:{gene_id}"

        try:
            result = self._release_script(keys=[key], args=[lock_id])
            return bool(result)
        except redis.exceptions.RedisError as e:
            print(f"Notch lock release error: {e}")
            return False

    def extend_gene(
        self, gene_id: str, lock_id: str, ttl_ms: Optional[int] = None
    ) -> bool:
        """
        Extend a gene lock's TTL.

        Args:
            gene_id: The gene ID to extend
            lock_id: The lock ID from claim_gene()
            ttl_ms: New TTL in milliseconds

        Returns:
            True if extended successfully, False otherwise
        """
        if ttl_ms is None:
            ttl_ms = self.default_ttl_ms

        key = f"{self._key_prefix}:{gene_id}"

        try:
            result = self._extend_script(keys=[key], args=[lock_id, ttl_ms])
            return bool(result)
        except redis.exceptions.RedisError as e:
            print(f"Notch lock extension error: {e}")
            return False

    def is_locked(self, gene_id: str) -> bool:
        """
        Check if a gene is currently locked.

        Args:
            gene_id: The gene ID to check

        Returns:
            True if locked, False otherwise
        """
        key = f"{self._key_prefix}:{gene_id}"
        return self.redis.exists(key) == 1

    def get_lock_holder(self, gene_id: str) -> Optional[str]:
        """
        Get the current lock holder for a gene.

        Args:
            gene_id: The gene ID to check

        Returns:
            Lock ID if locked, None otherwise
        """
        key = f"{self._key_prefix}:{gene_id}"
        return self.redis.get(key)

    def force_release(self, gene_id: str) -> bool:
        """
        Force release a lock (use with caution).

        This bypasses the lock holder check - only use for administrative
        purposes or deadlock resolution.

        Args:
            gene_id: The gene ID to unlock

        Returns:
            True if a lock was released, False if no lock existed
        """
        key = f"{self._key_prefix}:{gene_id}"
        return bool(self.redis.delete(key))


class NotchContext:
    """Context manager for gene locking."""

    def __init__(
        self,
        notch: NotchLock,
        gene_id: str,
        lock_id: Optional[str] = None,
        ttl_ms: Optional[int] = None,
    ):
        self.notch = notch
        self.gene_id = gene_id
        self.lock_id = lock_id
        self.ttl_ms = ttl_ms
        self.acquired = False
        self._actual_lock_id: Optional[str] = None

    def __enter__(self) -> "NotchContext":
        self.acquired, self._actual_lock_id = self.notch.claim_gene(
            self.gene_id, self.lock_id, self.ttl_ms
        )
        if not self.acquired:
            raise LockError(f"Failed to acquire lock for gene: {self.gene_id}")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.acquired and self._actual_lock_id:
            self.notch.release_gene(self.gene_id, self._actual_lock_id)
        return False

    @property
    def lock_id(self) -> Optional[str]:
        return self._actual_lock_id


class LockError(Exception):
    """Exception raised when lock acquisition fails."""

    pass
