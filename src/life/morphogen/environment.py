"""Morphogen concentration pool and environment management."""

import json
import uuid
import redis
from typing import Optional
from datetime import datetime
from dataclasses import dataclass


@dataclass
class Signal:
    """Represents a morphogen signal."""

    signal_id: str
    signal_type: str  # DIFFERENTIATE, ACTIVATE, INHIBIT, DECAY
    priority: int
    source_cell_id: str
    target_cell_id: str
    morphogen_type: str
    concentration: float
    payload: dict
    timestamp: str
    ttl_seconds: int = 300


class EnvironmentManager:
    """
    Manages the morphogen concentration pool using Redis.

    Key conventions:
    - morphogen:pool:{pool_name} - Hash for global concentration pool
    - morphogen:cell:{cell_id} - Hash for cell state
    - morphogen:cell:{cell_id}:concentrations - Hash for intracellular concentrations
    - morphogen:signal:queue - List for signal message queue
    - morphogen:event:log - Stream for event logging
    """

    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self.redis = redis.from_url(redis_url)
        self._pool_prefix = "morphogen:pool"
        self._cell_prefix = "morphogen:cell"
        self._signal_queue = "morphogen:signal:queue"
        self._event_log = "morphogen:event:log"

    def inject_signal(
        self,
        pool_name: str,
        morphogen_name: str,
        concentration: float,
        source_gene: str = "external",
    ) -> str:
        """
        Inject a morphogen signal into the concentration pool.

        Args:
            pool_name: Name of the concentration pool
            morphogen_name: Name of the morphogen
            concentration: Concentration level (0.0 - 1.0)
            source_gene: Gene/cell that emitted this signal

        Returns:
            Signal ID
        """
        signal_id = f"sig_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now().isoformat()

        # Update pool concentration
        pool_key = f"{self._pool_prefix}:{pool_name}"
        self.redis.hset(pool_key, morphogen_name, str(concentration))

        # Log event
        event = {
            "signal_id": signal_id,
            "type": "INJECT",
            "pool": pool_name,
            "morphogen": morphogen_name,
            "concentration": concentration,
            "source": source_gene,
            "timestamp": timestamp,
        }
        self.redis.xadd(self._event_log, event)

        return signal_id

    def check_concentration(
        self, pool_name: str, morphogen_name: str
    ) -> Optional[float]:
        """
        Check the current concentration of a morphogen in a pool.

        Args:
            pool_name: Name of the concentration pool
            morphogen_name: Name of the morphogen

        Returns:
            Current concentration or None if not found
        """
        pool_key = f"{self._pool_prefix}:{pool_name}"
        value = self.redis.hget(pool_key, morphogen_name)
        if value is None:
            return None
        return float(value)

    def get_all_concentrations(self, pool_name: str) -> dict[str, float]:
        """Get all morphogen concentrations in a pool."""
        pool_key = f"{self._pool_prefix}:{pool_name}"
        data = self.redis.hgetall(pool_key)
        return {k.decode(): float(v.decode()) for k, v in data.items()}

    def apply_decay(
        self, pool_name: str, morphogen_name: str, decay_rate: float
    ) -> float:
        """
        Apply decay to a morphogen concentration.

        Args:
            pool_name: Name of the concentration pool
            morphogen_name: Name of the morphogen
            decay_rate: Rate of decay (0.0 - 1.0)

        Returns:
            New concentration after decay
        """
        current = self.check_concentration(pool_name, morphogen_name)
        if current is None:
            return 0.0

        new_concentration = current * (1 - decay_rate)
        if new_concentration < 0.001:  # Threshold for "gone"
            new_concentration = 0.0

        pool_key = f"{self._pool_prefix}:{pool_name}"
        self.redis.hset(pool_key, morphogen_name, str(new_concentration))

        return new_concentration

    def create_cell(self, cell_id: str, initial_state: Optional[dict] = None) -> None:
        """
        Initialize a new cell in the environment.

        Args:
            cell_id: Unique identifier for the cell
            initial_state: Initial cell state data
        """
        cell_key = f"{self._cell_prefix}:{cell_id}"
        conc_key = f"{cell_key}:concentrations"

        state = {
            "id": cell_id,
            "state": "stem",  # stem, differentiating, differentiated, apoptotic
            "created_at": datetime.now().isoformat(),
            "active_genes": "",
        }
        if initial_state:
            state.update(initial_state)

        self.redis.hset(cell_key, mapping=state)
        self.redis.hset(conc_key, mapping={})

    def update_cell_state(
        self, cell_id: str, state: str, active_genes: Optional[list[str]] = None
    ) -> None:
        """Update a cell's state."""
        cell_key = f"{self._cell_prefix}:{cell_id}"
        update_data = {"state": state}
        if active_genes:
            update_data["active_genes"] = ",".join(active_genes)
        self.redis.hset(cell_key, mapping=update_data)

    def get_cell_state(self, cell_id: str) -> Optional[dict]:
        """Get a cell's current state."""
        cell_key = f"{self._cell_prefix}:{cell_id}"
        data = self.redis.hgetall(cell_key)
        if not data:
            return None
        return {k.decode(): v.decode() for k, v in data.items()}

    def update_cell_concentration(
        self, cell_id: str, morphogen_name: str, concentration: float
    ) -> None:
        """Update intracellular morphogen concentration for a cell."""
        conc_key = f"{self._cell_prefix}:{cell_id}:concentrations"
        self.redis.hset(conc_key, morphogen_name, str(concentration))

    def get_cell_concentrations(self, cell_id: str) -> dict[str, float]:
        """Get all intracellular morphogen concentrations for a cell."""
        conc_key = f"{self._cell_prefix}:{cell_id}:concentrations"
        data = self.redis.hgetall(conc_key)
        return {k.decode(): float(v.decode()) for k, v in data.items()}

    def publish_signal(
        self,
        signal_type: str,
        source_cell_id: str,
        target_cell_id: str,
        morphogen_type: str,
        concentration: float,
        payload: dict,
        priority: int = 1,
        ttl_seconds: int = 300,
    ) -> str:
        """
        Publish a signal to the signal queue.

        Args:
            signal_type: Type of signal (DIFFERENTIATE, ACTIVATE, etc.)
            source_cell_id: Cell that emitted the signal
            target_cell_id: Target cell
            morphogen_type: Type of morphogen
            concentration: Signal concentration
            payload: Additional signal data
            priority: Signal priority (higher = more urgent)
            ttl_seconds: Time to live in seconds

        Returns:
            Signal ID
        """
        signal_id = f"sig_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now().isoformat()

        signal = {
            "signal_id": signal_id,
            "type": signal_type,
            "priority": str(priority),
            "source_cell_id": source_cell_id,
            "target_cell_id": target_cell_id,
            "morphogen_type": morphogen_type,
            "concentration": str(concentration),
            "payload": json.dumps(payload),
            "timestamp": timestamp,
            "ttl_seconds": str(ttl_seconds),
        }

        self.redis.rpush(self._signal_queue, json.dumps(signal))

        # Also log the event
        self.redis.xadd(
            self._event_log,
            {
                "signal_id": signal_id,
                "event_type": "SIGNAL_PUBLISHED",
                "signal_type": signal_type,
                "source": source_cell_id,
                "target": target_cell_id,
                "timestamp": timestamp,
            },
        )

        return signal_id

    def consume_signals(self, max_count: int = 10) -> list[Signal]:
        """
        Consume signals from the queue.

        Args:
            max_count: Maximum number of signals to consume

        Returns:
            List of Signal objects
        """
        signals = []
        for _ in range(max_count):
            data = self.redis.lpop(self._signal_queue)
            if data is None:
                break
            signal_data = json.loads(data)
            signals.append(
                Signal(
                    signal_id=signal_data["signal_id"],
                    signal_type=signal_data["type"],
                    priority=int(signal_data["priority"]),
                    source_cell_id=signal_data["source_cell_id"],
                    target_cell_id=signal_data["target_cell_id"],
                    morphogen_type=signal_data["morphogen_type"],
                    concentration=float(signal_data["concentration"]),
                    payload=json.loads(signal_data["payload"]),
                    timestamp=signal_data["timestamp"],
                    ttl_seconds=int(signal_data["ttl_seconds"]),
                )
            )
        return signals

    def read_event_log(
        self, count: int = 10, block_ms: int = 0, last_id: str = "$"
    ) -> list[tuple[str, dict]]:
        """
        Read events from the event log stream.

        Args:
            count: Number of events to read
            block_ms: Block time in milliseconds (0 = no blocking)
            last_id: Last seen event ID

        Returns:
            List of (event_id, event_data) tuples
        """
        result = self.redis.xread(
            streams={self._event_log: last_id}, count=count, block=block_ms
        )
        if not result:
            return []

        events = []
        for stream_name, stream_events in result:
            for event_id, event_data in stream_events:
                decoded = {k.decode(): v.decode() for k, v in event_data.items()}
                events.append((event_id.decode(), decoded))

        return events

    def clear_pool(self, pool_name: str) -> None:
        """Clear a concentration pool."""
        pool_key = f"{self._pool_prefix}:{pool_name}"
        self.redis.delete(pool_key)

    def clear_all(self) -> None:
        """Clear all morphogen data (for testing)."""
        keys = self.redis.keys(f"{self._pool_prefix}:*")
        keys += self.redis.keys(f"{self._cell_prefix}:*")
        if keys:
            self.redis.delete(*keys)
        self.redis.delete(self._signal_queue)
