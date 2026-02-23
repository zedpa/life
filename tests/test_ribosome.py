"""Tests for ribosome module."""

import pytest
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.life.ribosome.translator import Ribosome, TranslationResult
from src.life.genome.models import Gene, Genome


@pytest.fixture
def temp_output_dir():
    """Create a temporary output directory."""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir)


@pytest.fixture
def sample_gene():
    """Create a sample gene for testing."""
    return Gene(
        id="gene_test_001",
        name="Test Gene",
        content="def hello():\n    return 'Hello, World!'",
        gene_type="code",
        language="python",
    )


@pytest.fixture
def sample_genome():
    """Create a sample genome for testing."""
    return Genome(
        id="genome_ribosome_test",
        name="Ribosome Test Genome",
        version="1.0.0",
        genes=[
            Gene(
                id="gene_001",
                name="Main Module",
                content="print('Hello')",
                gene_type="code",
                language="python",
            ),
            Gene(
                id="gene_002",
                name="Utils",
                content="def util(): pass",
                gene_type="code",
                language="python",
            ),
        ],
    )


class TestTranslationResult:
    """Tests for TranslationResult dataclass."""

    def test_successful_result(self, sample_gene, temp_output_dir):
        """Test creating a successful translation result."""
        result = TranslationResult(
            gene_id=sample_gene.id,
            success=True,
            output_path=temp_output_dir / "test.py",
            content=sample_gene.content,
        )

        assert result.success is True
        assert result.error is None
        assert result.output_path.exists() is False  # Not created yet

    def test_failed_result(self, sample_gene):
        """Test creating a failed translation result."""
        result = TranslationResult(
            gene_id=sample_gene.id,
            success=False,
            error="Translation failed",
        )

        assert result.success is False
        assert result.error == "Translation failed"
        assert result.output_path is None


class TestRibosome:
    """Tests for Ribosome class."""

    def test_ribosome_initialization(self, temp_output_dir):
        """Test Ribosome initialization."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        assert ribosome.output_dir == temp_output_dir
        assert ribosome.llm_provider == "dashscope"
        assert ribosome.model == "qwen-plus"
        assert len(ribosome._translation_history) == 0

    def test_translate_gene_success(self, sample_gene, temp_output_dir):
        """Test successful gene translation."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        result = ribosome.translate_gene(
            gene=sample_gene,
            file_path="output/test.py",
        )

        assert result.success is True
        assert result.output_path == temp_output_dir / "output" / "test.py"
        assert result.output_path.exists()
        assert result.output_path.read_text() == sample_gene.content

    def test_translate_gene_creates_directories(self, sample_gene, temp_output_dir):
        """Test that translation creates nested directories."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        result = ribosome.translate_gene(
            gene=sample_gene,
            file_path="deep/nested/path/test.py",
        )

        assert result.success is True
        assert result.output_path.exists()

    def test_translate_gene_with_context(self, sample_gene, temp_output_dir):
        """Test gene translation with context."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        context = {"module_name": "test_module", "version": "1.0.0"}
        result = ribosome.translate_gene(
            gene=sample_gene,
            file_path="test.py",
            context=context,
        )

        assert result.success is True

    def test_translate_gene_records_history(self, sample_gene, temp_output_dir):
        """Test that translation records history."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        ribosome.translate_gene(gene=sample_gene, file_path="test1.py")
        ribosome.translate_gene(gene=sample_gene, file_path="test2.py")

        history = ribosome.get_history()
        assert len(history) == 2

    def test_get_statistics(self, sample_gene, temp_output_dir):
        """Test translation statistics."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        ribosome.translate_gene(gene=sample_gene, file_path="test1.py")
        ribosome.translate_gene(gene=sample_gene, file_path="test2.py")

        stats = ribosome.get_statistics()

        assert stats["total"] == 2
        assert stats["successful"] == 2
        assert stats["failed"] == 0
        assert stats["success_rate"] == 1.0

    def test_translate_genome(self, sample_genome, temp_output_dir):
        """Test translating an entire genome."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        results = ribosome.translate_genome(genome=sample_genome)

        assert len(results) == 2
        assert all(r.success for r in results)

    def test_translate_genome_with_file_mapping(self, sample_genome, temp_output_dir):
        """Test genome translation with custom file mapping."""
        ribosome = Ribosome(output_dir=temp_output_dir)

        file_mapping = {
            "gene_001": "src/main.py",
            "gene_002": "src/utils.py",
        }

        results = ribosome.translate_genome(
            genome=sample_genome,
            file_mapping=file_mapping,
        )

        assert len(results) == 2
        assert (temp_output_dir / "src" / "main.py").exists()
        assert (temp_output_dir / "src" / "utils.py").exists()

    @patch("dashscope.Generation")
    @patch("dashscope.api_key")
    def test_generate_with_llm(self, mock_api_key, mock_generation, sample_gene, temp_output_dir):
        """Test LLM-based code generation."""
        # Mock the API response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.output.text = "# Generated code\ndef generated(): pass"
        mock_generation.call.return_value = mock_response

        ribosome = Ribosome(
            output_dir=temp_output_dir,
            api_key="test_key",
        )

        # Create a doc-type gene (should use LLM)
        doc_gene = Gene(
            id="gene_doc",
            name="Documentation Gene",
            content="Create a function that adds two numbers",
            gene_type="doc",
        )

        result = ribosome.translate_gene(gene=doc_gene, file_path="generated.py")

        assert result.success is True
        mock_generation.call.assert_called_once()


class TestShouldUseLlm:
    """Tests for LLM detection logic."""

    def test_doc_type_uses_llm(self):
        """Test that doc type genes use LLM."""
        gene = Gene(
            id="gene_doc",
            name="Doc",
            content="Some documentation",
            gene_type="doc",
        )
        ribosome = Ribosome(output_dir="/tmp")
        # Doc types should use LLM
        assert ribosome._should_use_llm(gene) is True

    def test_code_type_uses_llm(self):
        """Test that code type genes with language use LLM."""
        gene = Gene(
            id="gene_code",
            name="Code",
            content="print('hello')",
            gene_type="code",
            language="python",
        )
        ribosome = Ribosome(output_dir="/tmp")
        assert ribosome._should_use_llm(gene) is True

    def test_code_without_language_no_llm(self):
        """Test that code genes without language don't use LLM."""
        gene = Gene(
            id="gene_code",
            name="Code",
            content="print('hello')",
            gene_type="code",
        )
        ribosome = Ribosome(output_dir="/tmp")
        assert ribosome._should_use_llm(gene) is False
