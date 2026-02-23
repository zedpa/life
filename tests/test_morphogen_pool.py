"""Tests for morphogen environment manager."""

import pytest
import redis
import time

from src.life.morphogen.environment import EnvironmentManager, Signal


@pytest.fixture
def redis_url():
    """Redis URL for testing."""
    return "redis://localhost:6379/0"


@pytest.fixture
def env_manager(redis_url):
    """Create an EnvironmentManager instance."""
    manager = EnvironmentManager(redis_url)
    yield manager
    # Cleanup after test
    manager.clear_all()


@pytest.fixture
def redis_client(redis_url):
    """Create a Redis client for direct access."""
    client = redis.from_url(redis_url)
    yield client
    client.flushdb()


class TestEnvironmentManager:
    """Tests for EnvironmentManager class."""

    def test_inject_signal(self, env_manager):
        """Test injecting a morphogen signal."""
        signal_id = env_manager.inject_signal(
            pool_name="test_pool",
            morphogen_name="TEST_MORPHOGEN",
            concentration=0.75,
            source_gene="gene_test",
        )

        assert signal_id.startswith("sig_")

        # Verify concentration was set
        concentration = env_manager.check_concentration(
            "test_pool", "TEST_MORPHOGEN"
        )
        assert concentration == 0.75

    def test_check_concentration_not_exists(self, env_manager):
        """Test checking non-existent concentration."""
        result = env_manager.check_concentration("nonexistent", "MORPHOGEN")
        assert result is None

    def test_get_all_concentrations(self, env_manager):
        """Test getting all concentrations in a pool."""
        env_manager.inject_signal("multi_pool", "MORPH_A", 0.5)
        env_manager.inject_signal("multi_pool", "MORPH_B", 0.8)

        concentrations = env_manager.get_all_concentrations("multi_pool")

        assert len(concentrations) == 2
        assert concentrations["MORPH_A"] == 0.5
        assert concentrations["MORPH_B"] == 0.8

    def test_apply_decay(self, env_manager):
        """Test applying decay to a morphogen."""
        env_manager.inject_signal("decay_pool", "DECAY_MORPH", 1.0)

        # Apply 50% decay
        new_concentration = env_manager.apply_decay(
            "decay_pool", "DECAY_MORPH", 0.5
        )

        assert new_concentration == 0.5

        # Apply another 50% decay
        new_concentration = env_manager.apply_decay(
            "decay_pool", "DECAY_MORPH", 0.5
        )

        assert new_concentration == 0.25

    def test_apply_decay_below_threshold(self, env_manager):
        """Test decay below threshold becomes zero."""
        env_manager.inject_signal("tiny_pool", "TINY_MORPH", 0.001)

        # Apply decay that would go below threshold
        new_concentration = env_manager.apply_decay(
            "tiny_pool", "TINY_MORPH", 0.99
        )

        assert new_concentration == 0.0

    def test_create_cell(self, env_manager):
        """Test creating a new cell."""
        env_manager.create_cell("cell_test_001")

        state = env_manager.get_cell_state("cell_test_001")

        assert state is not None
        assert state["id"] == "cell_test_001"
        assert state["state"] == "stem"

    def test_create_cell_with_initial_state(self, env_manager):
        """Test creating a cell with custom initial state."""
        env_manager.create_cell(
            "cell_custom",
            initial_state={"custom_field": "custom_value"},
        )

        state = env_manager.get_cell_state("cell_custom")
        assert state["custom_field"] == "custom_value"

    def test_update_cell_state(self, env_manager):
        """Test updating cell state."""
        env_manager.create_cell("cell_update")

        env_manager.update_cell_state(
            "cell_update", "differentiated", ["gene_a", "gene_b"]
        )

        state = env_manager.get_cell_state("cell_update")
        assert state["state"] == "differentiated"
        assert "gene_a" in state["active_genes"]

    def test_update_cell_concentration(self, env_manager):
        """Test updating intracellular concentration."""
        env_manager.create_cell("cell_conc")

        env_manager.update_cell_concentration("cell_conc", "INTERNAL_MORPH", 0.6)

        concentrations = env_manager.get_cell_concentrations("cell_conc")
        assert concentrations["INTERNAL_MORPH"] == 0.6

    def test_publish_signal(self, env_manager):
        """Test publishing a signal to the queue."""
        signal_id = env_manager.publish_signal(
            signal_type="DIFFERENTIATE",
            source_cell_id="cell_source",
            target_cell_id="cell_target",
            morphogen_type="DIFF_SIGNAL",
            concentration=0.8,
            payload={"gene": "test_gene"},
            priority=2,
        )

        assert signal_id.startswith("sig_")

        # Consume and verify
        signals = env_manager.consume_signals(max_count=1)
        assert len(signals) == 1
        assert signals[0].signal_type == "DIFFERENTIATE"
        assert signals[0].concentration == 0.8
        assert signals[0].payload == {"gene": "test_gene"}

    def test_consume_multiple_signals(self, env_manager):
        """Test consuming multiple signals."""
        for i in range(5):
            env_manager.publish_signal(
                signal_type="ACTIVATE",
                source_cell_id=f"cell_{i}",
                target_cell_id="cell_target",
                morphogen_type="ACT_SIGNAL",
                concentration=0.5,
                payload={"index": i},
            )

        signals = env_manager.consume_signals(max_count=10)
        assert len(signals) == 5

    def test_consume_empty_queue(self, env_manager):
        """Test consuming from empty queue."""
        signals = env_manager.consume_signals()
        assert len(signals) == 0

    def test_read_event_log(self, env_manager):
        """Test reading event log."""
        # Generate some events
        env_manager.inject_signal("log_pool", "LOG_MORPH", 0.5)
        env_manager.publish_signal(
            "TEST", "cell_a", "cell_b", "TEST", 0.5, {}
        )

        # Small delay to ensure events are written
        time.sleep(0.01)

        events = env_manager.read_event_log(count=10)
        assert len(events) >= 2

    def test_clear_pool(self, env_manager):
        """Test clearing a specific pool."""
        env_manager.inject_signal("clear_pool", "MORPH", 0.9)
        env_manager.clear_pool("clear_pool")

        concentration = env_manager.check_concentration("clear_pool", "MORPH")
        assert concentration is None

    def test_clear_all(self, env_manager):
        """Test clearing all data."""
        env_manager.inject_signal("pool1", "M1", 0.5)
        env_manager.inject_signal("pool2", "M2", 0.6)
        env_manager.create_cell("cell_clear")

        env_manager.clear_all()

        # Verify everything is cleared
        conc = env_manager.check_concentration("pool1", "M1")
        assert conc is None

        state = env_manager.get_cell_state("cell_clear")
        assert state is None


class TestSignalDataclass:
    """Tests for Signal dataclass."""

    def test_signal_creation(self):
        """Test creating a Signal."""
        signal = Signal(
            signal_id="sig_test",
            signal_type="ACTIVATE",
            priority=1,
            source_cell_id="cell_src",
            target_cell_id="cell_tgt",
            morphogen_type="TEST",
            concentration=0.75,
            payload={"key": "value"},
            timestamp="2026-02-23T10:00:00Z",
            ttl_seconds=300,
        )

        assert signal.signal_id == "sig_test"
        assert signal.signal_type == "ACTIVATE"
        assert signal.payload == {"key": "value"}
