"""Genome parser for MD files with YAML frontmatter."""

import re
import yaml
from pathlib import Path
from typing import Optional

from .models import (
    Genome,
    Gene,
    RegulatoryNetwork,
    MorphogenSpec,
    DevelopmentStage,
    DevelopmentConfig,
)


class GenomeParserError(Exception):
    """Exception raised when genome parsing fails."""

    pass


class GenomeParser:
    """
    Parses Markdown files with YAML frontmatter into Genome objects.

    Expected format:
    ```
    ---
    genome:
      id: "genome_xxx"
      name: "..."
      version: "0.1.0"

    development:
      stages:
        - name: "gastrulation"
          order: 1
          genes: ["gene1", "gene2"]

    morphogens:
      - name: "SIGNAL_X"
        source_gene: "gene1"
        initial_concentration: 1.0
        decay_rate: 0.1

    regulatory_network:
      activations:
        - regulator: "gene1"
          targets: ["gene2", "gene3"]
      inhibitions: []
    ---

    # Markdown content (gene body)
    ```
    """

    FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

    def __init__(self):
        pass

    def parse(self, content: str, source_path: Optional[str] = None) -> Genome:
        """
        Parse a Markdown file content into a Genome object.

        Args:
            content: The raw markdown file content
            source_path: Optional path to the source file (for error messages)

        Returns:
            A fully populated Genome object

        Raises:
            GenomeParserError: If the frontmatter is invalid or missing required fields
        """
        # Extract frontmatter
        match = self.FRONTMATTER_PATTERN.match(content)
        if not match:
            raise GenomeParserError(
                f"No YAML frontmatter found in {source_path or 'input'}"
            )

        frontmatter_yaml = match.group(1)
        body_content = content[match.end():].strip()

        # Parse YAML
        try:
            frontmatter = yaml.safe_load(frontmatter_yaml)
        except yaml.YAMLError as e:
            raise GenomeParserError(f"Invalid YAML in frontmatter: {e}")

        if not frontmatter:
            raise GenomeParserError("Empty frontmatter")

        # Extract and validate genome metadata
        genome_data = frontmatter.get("genome", {})
        if not genome_data.get("id"):
            raise GenomeParserError("Missing required field: genome.id")
        if not genome_data.get("name"):
            raise GenomeParserError("Missing required field: genome.name")

        # Parse development stages
        dev_data = frontmatter.get("development", {})
        stages = []
        for stage in dev_data.get("stages", []):
            stages.append(DevelopmentStage(
                name=stage.get("name", "unknown"),
                order=stage.get("order", 0),
                genes=stage.get("genes", [])
            ))
        development = DevelopmentConfig(stages=stages)

        # Parse morphogens
        morphogens = []
        for m in frontmatter.get("morphogens", []):
            morphogens.append(MorphogenSpec(
                name=m.get("name", "UNKNOWN"),
                source_gene=m.get("source_gene", ""),
                initial_concentration=m.get("initial_concentration", 1.0),
                decay_rate=m.get("decay_rate", 0.1),
                diffusion_rate=m.get("diffusion_rate", 0.05)
            ))

        # Parse regulatory network
        reg_data = frontmatter.get("regulatory_network", {})
        regulatory_network = RegulatoryNetwork(
            activations=reg_data.get("activations", []),
            inhibitions=reg_data.get("inhibitions", [])
        )

        # Build genome
        genome = Genome(
            id=genome_data.get("id"),
            name=genome_data.get("name"),
            version=genome_data.get("version", "0.1.0"),
            description=genome_data.get("description"),
            development=development,
            morphogens=morphogens,
            regulatory_network=regulatory_network,
            body_content=body_content,
        )

        # Extract genes from body content (heuristic parsing)
        genome.genes = self._extract_genes_from_body(body_content, genome)

        return genome

    def parse_file(self, file_path: str | Path) -> Genome:
        """
        Parse a Markdown file into a Genome object.

        Args:
            file_path: Path to the .md file

        Returns:
            A fully populated Genome object
        """
        path = Path(file_path)
        if not path.exists():
            raise GenomeParserError(f"File not found: {file_path}")

        content = path.read_text(encoding="utf-8")
        return self.parse(content, source_path=str(path))

    def _extract_genes_from_body(self, body: str, genome: Genome) -> list[Gene]:
        """
        Extract gene candidates from the markdown body.

        This uses heuristics to identify code blocks and sections.
        """
        genes = []

        # Look for code blocks with language specification
        code_block_pattern = re.compile(r"```(\w+)?\n(.*?)```", re.DOTALL)

        for i, match in enumerate(code_block_pattern.finditer(body)):
            language = match.group(1) or "text"
            content = match.group(2).strip()

            if content:
                genes.append(Gene(
                    id=f"{genome.id}_gene_{i}",
                    name=f"Code block {i}",
                    content=content,
                    gene_type="code",
                    language=language,
                ))

        # If no code blocks found, treat the entire body as one gene
        if not genes and body.strip():
            genes.append(Gene(
                id=f"{genome.id}_main",
                name="Main content",
                content=body,
                gene_type="doc",
            ))

        return genes

    def to_redis_format(self, genome: Genome) -> dict:
        """
        Convert a Genome to Redis storage format.

        Returns a dict with:
        - 'data': Full genome JSON
        - 'id': Genome ID (for key construction)
        - 'genes': List of gene data
        - 'morphogens': List of morphogen specs
        """
        return {
            "id": genome.id,
            "name": genome.name,
            "version": genome.version,
            "data": genome.model_dump_json(),
            "genes_count": len(genome.genes),
            "morphogens_count": len(genome.morphogens),
            "stages_count": len(genome.development.stages),
        }

    def to_redis_gene_format(self, gene: Gene, genome_id: str) -> dict:
        """Convert a single gene to Redis hash format."""
        return {
            "id": gene.id,
            "genome_id": genome_id,
            "name": gene.name,
            "content": gene.content,
            "gene_type": gene.gene_type,
            "language": gene.language or "",
            "dependencies": ",".join(gene.dependencies) if gene.dependencies else "",
            "tags": ",".join(gene.tags) if gene.tags else "",
            "metadata": str(gene.metadata) if gene.metadata else "",
        }
