"""Ribosome module - Agent-based code generation using LLM."""

import logging
from pathlib import Path
from typing import Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime

from ..genome.models import Gene, Genome

logger = logging.getLogger(__name__)


@dataclass
class TranslationResult:
    """Result of translating a gene into code."""

    gene_id: str
    success: bool
    output_path: Optional[Path] = None
    content: str = ""
    error: Optional[str] = None
    tokens_used: int = 0
    duration_ms: int = 0


class Ribosome:
    """
    The Ribosome translates genes (specifications) into proteins (code files).

    This module uses an LLM (Qwen via DashScope) to generate code based on
    gene content and context.

    Key responsibilities:
    - Parse gene content and extract requirements
    - Generate appropriate code using LLM
    - Write generated code to files
    - Track translation history
    """

    def __init__(
        self,
        output_dir: str | Path,
        llm_provider: str = "dashscope",
        model: str = "qwen-plus",
        api_key: Optional[str] = None,
    ):
        """
        Initialize the Ribosome.

        Args:
            output_dir: Directory for generated code
            llm_provider: LLM provider (currently only 'dashscope')
            model: Model name to use
            api_key: API key for LLM provider
        """
        self.output_dir = Path(output_dir)
        self.llm_provider = llm_provider
        self.model = model
        self.api_key = api_key

        # Translation history
        self._translation_history: list[TranslationResult] = []

        # Optional LLM client (lazy initialized)
        self._llm_client = None

        logger.info(f"Ribosome initialized with model: {model}")

    def translate_gene(
        self,
        gene: Gene,
        file_path: str | Path,
        context: Optional[dict] = None,
    ) -> TranslationResult:
        """
        Translate a gene into a code file.

        Args:
            gene: The gene to translate
            file_path: Path for the output file
            context: Additional context for translation

        Returns:
            TranslationResult with success status and output
        """
        start_time = datetime.now()
        output_path = self.output_dir / file_path

        try:
            logger.info(f"Translating gene: {gene.id} -> {file_path}")

            # Ensure output directory exists
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Generate code content
            if self._should_use_llm(gene):
                content = self._generate_with_llm(gene, context)
            else:
                content = gene.content

            # Write the file
            output_path.write_text(content, encoding="utf-8")

            result = TranslationResult(
                gene_id=gene.id,
                success=True,
                output_path=output_path,
                content=content,
            )

        except Exception as e:
            logger.error(f"Translation failed for {gene.id}: {e}")
            result = TranslationResult(
                gene_id=gene.id,
                success=False,
                error=str(e),
            )

        # Record duration
        result.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        self._translation_history.append(result)

        return result

    def _should_use_llm(self, gene: Gene) -> bool:
        """Determine if LLM should be used for this gene."""
        # Use LLM if gene has natural language content (not already code)
        if gene.gene_type == "doc":
            return True
        # Use LLM for code generation if content looks like a spec
        if gene.gene_type == "code" and gene.language:
            return True
        return False

    def _generate_with_llm(self, gene: Gene, context: Optional[dict]) -> str:
        """
        Generate code using LLM.

        Args:
            gene: The gene to generate code for
            context: Additional context

        Returns:
            Generated code content
        """
        if self.llm_provider == "dashscope":
            return self._generate_with_dashscope(gene, context)
        else:
            # Fallback: return gene content as-is
            return gene.content

    def _generate_with_dashscope(
        self, gene: Gene, context: Optional[dict]
    ) -> str:
        """Generate code using DashScope (Qwen)."""
        try:
            import dashscope
            from dashscope import Generation

            if self.api_key:
                dashscope.api_key = self.api_key

            # Build the prompt
            prompt = self._build_generation_prompt(gene, context)

            # Call the API
            response = Generation.call(
                model=self.model,
                prompt=prompt,
                temperature=0.7,
                max_tokens=4096,
            )

            if response.status_code == 200:
                return response.output.text
            else:
                logger.warning(
                    f"DashScope API error: {response.code} - {response.message}"
                )
                return gene.content

        except ImportError:
            logger.warning("dashscope not installed, using gene content as-is")
            return gene.content
        except Exception as e:
            logger.error(f"DashScope generation error: {e}")
            return gene.content

    def _build_generation_prompt(
        self, gene: Gene, context: Optional[dict]
    ) -> str:
        """Build a prompt for code generation."""
        parts = []

        # System context
        parts.append(
            "You are an expert software developer. Generate clean, "
            "well-documented code based on the following specification."
        )

        # Gene context
        if context:
            parts.append(f"\nContext:\n{context}")

        # Gene content (the specification)
        parts.append(f"\nSpecification:\n{gene.content}")

        # Output format hints
        if gene.language:
            parts.append(f"\nPlease generate {gene.language} code.")

        if gene.gene_type == "test":
            parts.append(
                "\nPlease generate comprehensive tests including "
                "edge cases and error handling."
            )

        # Return the full prompt
        return "\n".join(parts)

    def translate_genome(
        self,
        genome: Genome,
        file_mapping: Optional[dict[str, str]] = None,
    ) -> list[TranslationResult]:
        """
        Translate an entire genome into a project.

        Args:
            genome: The genome to translate
            file_mapping: Optional mapping of gene IDs to file paths

        Returns:
            List of TranslationResult for each gene
        """
        results = []

        # If no file mapping provided, use genes from genome
        if file_mapping is None:
            file_mapping = {}
            for i, gene in enumerate(genome.genes):
                # Default file path based on gene type
                ext = "py" if gene.language == "python" else "txt"
                file_mapping[gene.id] = f"output/gene_{i}.{ext}"

        # Translate each gene
        for gene in genome.genes:
            file_path = file_mapping.get(gene.id, f"output/{gene.id}.txt")
            result = self.translate_gene(gene, file_path)
            results.append(result)

        return results

    def get_history(self) -> list[TranslationResult]:
        """Get the translation history."""
        return self._translation_history.copy()

    def get_statistics(self) -> dict:
        """Get translation statistics."""
        total = len(self._translation_history)
        successful = sum(1 for r in self._translation_history if r.success)
        failed = total - successful
        total_tokens = sum(r.tokens_used for r in self._translation_history)
        total_duration = sum(r.duration_ms for r in self._translation_history)

        return {
            "total": total,
            "successful": successful,
            "failed": failed,
            "success_rate": successful / total if total > 0 else 0,
            "total_tokens": total_tokens,
            "total_duration_ms": total_duration,
            "avg_duration_ms": total_duration / total if total > 0 else 0,
        }
