"""Tests for genome parser."""

import pytest
import yaml
from pathlib import Path

from src.life.genome.parser import GenomeParser, GenomeParserError
from src.life.genome.models import Genome, RegulatoryNetwork


# Sample genome content for testing
SAMPLE_GENOME = """---
genome:
  id: "genome_test_api"
  name: "Test API Genome"
  version: "1.0.0"
  description: "A test genome"

development:
  stages:
    - name: "gastrulation"
      order: 1
      genes: ["scaffold", "config"]
    - name: "organogenesis"
      order: 2
      genes: ["models", "routes"]

morphogens:
  - name: "API_SIGNAL"
    source_gene: "routes"
    initial_concentration: 0.9
    decay_rate: 0.15

regulatory_network:
  activations:
    - regulator: "scaffold"
      targets: ["config", "models"]
  inhibitions:
    - inhibitor: "config"
      targets: ["deprecated"]
---

# API Implementation

This genome generates a REST API.

## Models

```python
class User:
    id: int
    name: str
    email: str
```

## Routes

```python
@app.get("/users")
def get_users():
    return []
```
"""


class TestGenomeParser:
    """Tests for GenomeParser class."""

    @pytest.fixture
    def parser(self):
        """Create a parser instance."""
        return GenomeParser()

    @pytest.fixture
    def sample_file(self, tmp_path):
        """Create a temporary sample genome file."""
        file_path = tmp_path / "test_genome.md"
        file_path.write_text(SAMPLE_GENOME)
        return file_path

    def test_parse_valid_genome(self, parser, sample_file):
        """Test parsing a valid genome file."""
        genome = parser.parse_file(sample_file)

        assert genome.id == "genome_test_api"
        assert genome.name == "Test API Genome"
        assert genome.version == "1.0.0"
        assert genome.description == "A test genome"

    def test_parse_development_stages(self, parser, sample_file):
        """Test parsing development stages."""
        genome = parser.parse_file(sample_file)

        assert len(genome.development.stages) == 2
        assert genome.development.stages[0].name == "gastrulation"
        assert genome.development.stages[0].order == 1
        assert genome.development.stages[0].genes == ["scaffold", "config"]

    def test_parse_morphogens(self, parser, sample_file):
        """Test parsing morphogen specifications."""
        genome = parser.parse_file(sample_file)

        assert len(genome.morphogens) == 1
        morphogen = genome.morphogens[0]
        assert morphogen.name == "API_SIGNAL"
        assert morphogen.source_gene == "routes"
        assert morphogen.initial_concentration == 0.9
        assert morphogen.decay_rate == 0.15

    def test_parse_regulatory_network(self, parser, sample_file):
        """Test parsing regulatory network."""
        genome = parser.parse_file(sample_file)

        network = genome.regulatory_network
        assert len(network.activations) == 1
        assert network.activations[0]["regulator"] == "scaffold"
        assert "config" in network.activations[0]["targets"]

    def test_extract_genes_from_body(self, parser, sample_file):
        """Test gene extraction from markdown body."""
        genome = parser.parse_file(sample_file)

        assert len(genome.genes) == 2
        assert genome.genes[0].language == "python"
        assert "class User" in genome.genes[0].content

    def test_parse_missing_frontmatter(self, parser):
        """Test error handling for missing frontmatter."""
        with pytest.raises(GenomeParserError) as exc_info:
            parser.parse("# No frontmatter\n\nJust content")
        assert "No YAML frontmatter found" in str(exc_info.value)

    def test_parse_missing_genome_id(self, parser):
        """Test error handling for missing genome ID."""
        invalid_content = """---
genome:
  name: "No ID Genome"
---

Content here.
"""
        with pytest.raises(GenomeParserError) as exc_info:
            parser.parse(invalid_content)
        assert "genome.id" in str(exc_info.value)

    def test_parse_missing_genome_name(self, parser):
        """Test error handling for missing genome name."""
        invalid_content = """---
genome:
  id: "genome_no_name"
---

Content here.
"""
        with pytest.raises(GenomeParserError) as exc_info:
            parser.parse(invalid_content)
        assert "genome.name" in str(exc_info.value)

    def test_parse_file_not_found(self, parser):
        """Test error handling for non-existent file."""
        with pytest.raises(GenomeParserError) as exc_info:
            parser.parse_file("/non/existent/path.md")
        assert "File not found" in str(exc_info.value)

    def test_to_redis_format(self, parser, sample_file):
        """Test Redis format conversion."""
        genome = parser.parse_file(sample_file)
        redis_data = parser.to_redis_format(genome)

        assert redis_data["id"] == "genome_test_api"
        assert redis_data["name"] == "Test API Genome"
        assert "data" in redis_data
        assert redis_data["genes_count"] == 2
        assert redis_data["morphogens_count"] == 1

    def test_to_redis_gene_format(self, parser):
        """Test gene Redis format conversion."""
        from src.life.genome.models import Gene

        gene = Gene(
            id="gene_test",
            name="Test Gene",
            content="print('hello')",
            gene_type="code",
            language="python",
            dependencies=["dep1", "dep2"],
            tags=["test", "sample"],
        )

        redis_data = parser.to_redis_gene_format(gene, "genome_test")

        assert redis_data["id"] == "gene_test"
        assert redis_data["genome_id"] == "genome_test"
        assert redis_data["dependencies"] == "dep1,dep2"
        assert redis_data["tags"] == "test,sample"

    def test_regulatory_network_helpers(self, parser):
        """Test RegulatoryNetwork helper methods."""
        network = RegulatoryNetwork(
            activations=[
                {"regulator": "gene_a", "targets": ["gene_b", "gene_c"]},
                {"regulator": "gene_b", "targets": ["gene_d"]},
            ],
            inhibitions=[{"inhibitor": "gene_c", "targets": ["gene_d"]}],
        )

        # Test get_activators
        activators = network.get_activators("gene_b")
        assert "gene_a" in activators

        # Test get_targets
        targets = network.get_targets("gene_a")
        assert "gene_b" in targets
        assert "gene_c" in targets

        # Test is_inhibited
        assert network.is_inhibited("gene_d") is True
        assert network.is_inhibited("gene_a") is False


class TestGenomeModels:
    """Tests for Pydantic models."""

    def test_gene_creation(self):
        """Test creating a Gene model."""
        from src.life.genome.models import Gene

        gene = Gene(
            name="Test Gene",
            content="def test(): pass",
            language="python",
        )

        assert gene.name == "Test Gene"
        assert gene.language == "python"
        assert gene.id.startswith("gene_")

    def test_genome_to_dict(self):
        """Test Genome serialization."""
        genome = Genome(
            id="genome_serialization_test",
            name="Serialization Test",
            version="1.0.0",
        )

        data = genome.to_dict()
        assert data["id"] == "genome_serialization_test"
        assert data["name"] == "Serialization Test"

    def test_genome_to_redis_hash(self):
        """Test Genome Redis hash format."""
        genome = Genome(
            id="genome_hash_test",
            name="Hash Test",
            version="2.0.0",
        )

        redis_hash = genome.to_redis_hash()
        assert redis_hash["id"] == "genome_hash_test"
        assert "data" in redis_hash
        # Verify data is valid JSON
        import json
        parsed = json.loads(redis_hash["data"])
        assert parsed["name"] == "Hash Test"
