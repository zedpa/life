"""Tests for orchestrator module."""

import pytest
import tempfile
import shutil
from pathlib import Path

from src.life.orchestrator.zygote import Zygote, EmbryoState
from src.life.genome.models import Genome, DevelopmentStage, MorphogenSpec, RegulatoryNetwork


@pytest.fixture
def sample_genome():
    """Create a sample genome for testing."""
    return Genome(
        id="genome_test_zygote",
        name="Test Zygote Genome",
        version="1.0.0",
        development={
            "stages": [
                {"name": "gastrulation", "order": 1, "genes": ["gene_a"]},
                {"name": "organogenesis", "order": 2, "genes": ["gene_b"]},
            ]
        },
        morphogens=[
            {"name": "SIGNAL_A", "source_gene": "gene_a", "initial_concentration": 0.8},
        ],
        regulatory_network={
            "activations": [
                {"regulator": "gene_a", "targets": ["gene_b"]}
            ],
            "inhibitions": [],
        },
        body_content="# Test Genome\n\nTest content here.",
    )


@pytest.fixture
def temp_output_dir():
    """Create a temporary output directory."""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir)


class TestEmbryoState:
    """Tests for EmbryoState dataclass."""

    def test_initial_state(self, sample_genome, temp_output_dir):
        """Test initial embryo state."""
        state = EmbryoState(
            genome_id=sample_genome.id,
            output_dir=temp_output_dir,
        )

        assert state.genome_id == "genome_test_zygote"
        assert state.status == "initialized"
        assert state.current_stage is None
        assert len(state.completed_stages) == 0
        assert len(state.active_genes) == 0
        assert state.error is None


class TestZygote:
    """Tests for Zygote class."""

    @pytest.mark.skip(reason="Requires Redis connection")
    def test_zygote_creation(self, sample_genome, temp_output_dir):
        """Test creating a zygote from a genome."""
        zygote = Zygote(
            genome=sample_genome,
            output_dir=temp_output_dir,
            redis_url="redis://localhost:6379/0",
        )

        assert zygote.genome.id == "genome_test_zygote"
        assert zygote.output_dir == temp_output_dir
        assert zygote.state.status == "initialized"

    @pytest.mark.skip(reason="Requires Redis connection")
    def test_zygote_from_file(self, temp_output_dir, tmp_path):
        """Test creating a zygote from a genome file."""
        # Create a temporary genome file
        genome_file = tmp_path / "test_genome.md"
        genome_file.write_text("""---
genome:
  id: "genome_file_test"
  name: "File Test Genome"
  version: "1.0.0"

development:
  stages:
    - name: "gastrulation"
      order: 1
      genes: ["gene1"]

morphogens: []
regulatory_network:
  activations: []
  inhibitions: []
---

# Test Content
""")

        zygote = Zygote.from_file(
            genome_file=genome_file,
            output_dir=temp_output_dir,
        )

        assert zygote.genome.id == "genome_file_test"
        assert zygote.genome.name == "File Test Genome"

    @pytest.mark.skip(reason="Requires Redis connection")
    def test_zygote_activate(self, sample_genome, temp_output_dir):
        """Test zygote activation."""
        zygote = Zygote(
            genome=sample_genome,
            output_dir=temp_output_dir,
            redis_url="redis://localhost:6379/0",
        )

        success = zygote.activate()
        assert success is True
        assert zygote.state.status == "developing"

    @pytest.mark.skip(reason="Requires Redis connection")
    def test_zygote_get_status(self, sample_genome, temp_output_dir):
        """Test getting zygote status."""
        zygote = Zygote(
            genome=sample_genome,
            output_dir=temp_output_dir,
        )

        status = zygote.get_status()

        assert status["genome_id"] == "genome_test_zygote"
        assert status["genome_name"] == "Test Zygote Genome"
        assert status["status"] == "initialized"
