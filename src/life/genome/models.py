"""Pydantic models for genome representation."""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
import uuid


class Gene(BaseModel):
    """Represents a single gene in the genome."""

    id: str = Field(default_factory=lambda: f"gene_{uuid.uuid4().hex[:8]}")
    name: str
    content: str
    gene_type: str = "code"  # code, test, config, doc
    language: Optional[str] = None  # python, javascript, etc.
    dependencies: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)

    class Config:
        json_schema_extra = {
            "example": {
                "id": "gene_user_model",
                "name": "User Model",
                "content": "class User(Base): ...",
                "gene_type": "code",
                "language": "python",
                "dependencies": ["gene_base_model"],
                "tags": ["model", "database"]
            }
        }


class RegulatoryNetwork(BaseModel):
    """Represents the regulatory network controlling gene expression."""

    activations: list[dict] = Field(default_factory=list)
    inhibitions: list[dict] = Field(default_factory=list)

    def get_activators(self, gene_id: str) -> list[str]:
        """Get all genes that activate the given gene."""
        activators = []
        for activation in self.activations:
            if gene_id in activation.get("targets", []):
                activators.append(activation.get("regulator"))
        return activators

    def get_targets(self, regulator_id: str) -> list[str]:
        """Get all genes activated by the given regulator."""
        targets = []
        for activation in self.activations:
            if activation.get("regulator") == regulator_id:
                targets.extend(activation.get("targets", []))
        return targets

    def is_inhibited(self, gene_id: str) -> bool:
        """Check if the gene is inhibited."""
        for inhibition in self.inhibitions:
            if gene_id in inhibition.get("targets", []):
                return True
        return False


class MorphogenSpec(BaseModel):
    """Specification for a morphogen signal."""

    name: str
    source_gene: str
    initial_concentration: float = 1.0
    decay_rate: float = 0.1
    diffusion_rate: float = 0.05


class DevelopmentStage(BaseModel):
    """Represents a stage in development."""

    name: str
    order: int
    genes: list[str] = Field(default_factory=list)


class GenomeMetadata(BaseModel):
    """Metadata for a genome."""

    id: str = Field(default_factory=lambda: f"genome_{uuid.uuid4().hex[:8]}")
    name: str
    version: str = "0.1.0"
    description: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class DevelopmentConfig(BaseModel):
    """Development configuration."""

    stages: list[DevelopmentStage] = Field(default_factory=list)


class Genome(BaseModel):
    """
    Represents a complete genome.

    A genome is composed of:
    - Metadata (id, name, version)
    - Development configuration (stages)
    - Morphogen specifications
    - Regulatory network
    - Gene content (in the markdown body)
    """

    id: str
    name: str
    version: str = "0.1.0"
    description: Optional[str] = None

    development: DevelopmentConfig = Field(default_factory=DevelopmentConfig)
    morphogens: list[MorphogenSpec] = Field(default_factory=list)
    regulatory_network: RegulatoryNetwork = Field(default_factory=RegulatoryNetwork)

    # The raw content from the markdown body (after frontmatter)
    body_content: str = ""

    # Parsed genes from the body content
    genes: list[Gene] = Field(default_factory=list)

    def to_dict(self) -> dict:
        """Convert to dictionary for Redis storage."""
        return self.model_dump(mode='json')

    def to_redis_hash(self) -> dict[str, str]:
        """Convert to Redis hash format."""
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "data": self.model_dump_json()
        }

    class Config:
        json_schema_extra = {
            "example": {
                "id": "genome_api_service",
                "name": "REST API Service Genome",
                "version": "0.1.0",
                "development": {
                    "stages": [
                        {"name": "gastrulation", "order": 1, "genes": ["scaffold", "config"]}
                    ]
                },
                "morphogens": [
                    {"name": "API_ENDPOINT", "source_gene": "routes", "initial_concentration": 1.0}
                ]
            }
        }
