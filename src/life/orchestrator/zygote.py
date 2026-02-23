"""Zygote class - Entry point for embryogenesis."""

import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime

from ..genome.parser import GenomeParser
from ..genome.models import Genome, DevelopmentStage, Gene
from ..morphogen.environment import EnvironmentManager, Signal
from ..notch.lock import NotchLock, NotchContext, LockError

logger = logging.getLogger(__name__)


@dataclass
class EmbryoState:
    """Represents the state of a developing embryo."""

    genome_id: str
    output_dir: Path
    current_stage: Optional[str] = None
    completed_stages: list[str] = field(default_factory=list)
    active_genes: list[str] = field(default_factory=list)
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    status: str = "initialized"  # initialized, developing, paused, completed, failed
    error: Optional[str] = None


class Zygote:
    """
    Represents a zygote - the initial cell that will undergo embryogenesis.

    A zygote contains:
    - A genome (the DNA specification)
    - An environment manager (morphogen concentration pool)
    - A notch lock manager (for conflict prevention)
    - Development state tracking

    The zygote is the entry point for the software embryogenesis process.
    """

    def __init__(
        self,
        genome: Genome,
        output_dir: str | Path,
        redis_url: str = "redis://localhost:6379/0",
    ):
        """
        Initialize a zygote from a genome.

        Args:
            genome: The genome to develop
            output_dir: Directory where generated code will be written
            redis_url: Redis URL for state management
        """
        self.genome = genome
        self.output_dir = Path(output_dir)
        self.redis_url = redis_url

        # Initialize subsystems
        self.env_manager = EnvironmentManager(redis_url)
        self.notch_lock = NotchLock(redis_url)

        # Initialize embryo state
        self.state = EmbryoState(
            genome_id=genome.id,
            output_dir=self.output_dir,
        )

        # Create the initial cell
        self._cell_id = f"cell_{genome.id}_zygote"
        self.env_manager.create_cell(
            self._cell_id,
            initial_state={
                "genome_id": genome.id,
                "stage": "zygote",
            },
        )

        logger.info(f"Zygote created for genome: {genome.id}")

    @classmethod
    def from_file(
        cls,
        genome_file: str | Path,
        output_dir: str | Path,
        redis_url: str = "redis://localhost:6379/0",
    ) -> "Zygote":
        """
        Create a zygote from a genome file.

        Args:
            genome_file: Path to the .md genome file
            output_dir: Directory for generated code
            redis_url: Redis URL

        Returns:
            A Zygote instance
        """
        parser = GenomeParser()
        genome = parser.parse_file(genome_file)
        return cls(genome, output_dir, redis_url)

    def activate(self) -> bool:
        """
        Activate the zygote to begin development.

        This injects initial morphogen signals and starts the
        development process.

        Returns:
            True if activation successful, False otherwise
        """
        try:
            logger.info(f"Activating zygote: {self.genome.id}")

            # Inject initial morphogens from genome specification
            for morphogen in self.genome.morphogens:
                signal_id = self.env_manager.inject_signal(
                    pool_name=f"{self.genome.id}_pool",
                    morphogen_name=morphogen.name,
                    concentration=morphogen.initial_concentration,
                    source_gene=morphogen.source_gene,
                )
                logger.debug(f"Injected morphogen: {morphogen.name} (signal: {signal_id})")

            # Update cell state
            self.env_manager.update_cell_state(
                self._cell_id,
                state="activating",
            )

            self.state.status = "developing"

            logger.info(f"Zygote activated: {self.genome.id}")
            return True

        except Exception as e:
            logger.error(f"Zygote activation failed: {e}")
            self.state.status = "failed"
            self.state.error = str(e)
            return False

    def develop(self) -> bool:
        """
        Run the complete development process.

        This executes all development stages in order, expressing genes
        and generating code.

        Returns:
            True if development completed successfully
        """
        try:
            self.state.status = "developing"

            # Sort stages by order
            stages = sorted(
                self.genome.development.stages,
                key=lambda s: s.order,
            )

            for stage in stages:
                self.state.current_stage = stage.name
                logger.info(f"Executing stage: {stage.name}")

                success = self._execute_stage(stage)
                if not success:
                    logger.error(f"Stage failed: {stage.name}")
                    self.state.status = "failed"
                    self.state.error = f"Stage {stage.name} failed"
                    return False

                self.state.completed_stages.append(stage.name)

            self.state.status = "completed"
            self.state.current_stage = None
            logger.info(f"Development completed for: {self.genome.id}")
            return True

        except Exception as e:
            logger.error(f"Development error: {e}")
            self.state.status = "failed"
            self.state.error = str(e)
            return False

    def _execute_stage(self, stage: DevelopmentStage) -> bool:
        """
        Execute a single development stage.

        Args:
            stage: The stage to execute

        Returns:
            True if successful
        """
        # Inject stage-specific morphogens
        pool_name = f"{self.genome.id}_{stage.name}"

        for gene_id in stage.genes:
            # Try to acquire lock for this gene
            try:
                with NotchContext(self.notch_lock, gene_id, ttl_ms=60000):
                    logger.debug(f"Expressing gene: {gene_id}")

                    # Find the gene in genome
                    gene = self._find_gene_by_id(gene_id)
                    if gene:
                        self._express_gene(gene, pool_name)
                    else:
                        logger.warning(f"Gene not found: {gene_id}")

            except LockError as e:
                logger.error(f"Could not acquire lock for gene {gene_id}: {e}")
                return False

        return True

    def _find_gene_by_id(self, gene_id: str) -> Optional[Gene]:
        """Find a gene by its ID in the genome."""
        # First check parsed genes
        for gene in self.genome.genes:
            if gene.id == gene_id or gene.name == gene_id:
                return gene

        # If not found, create a placeholder gene from body content
        if self.genome.body_content:
            return Gene(
                id=gene_id,
                name=gene_id,
                content=self.genome.body_content,
                gene_type="code",
            )

        return None

    def _express_gene(self, gene: Gene, pool_name: str) -> None:
        """
        Express a gene - generate its code output.

        Args:
            gene: The gene to express
            pool_name: Morphogen pool name
        """
        # Update cell state
        self.env_manager.update_cell_state(
            self._cell_id,
            state="expressing",
            active_genes=[gene.id],
        )

        # Add gene to active list
        if gene.id not in self.state.active_genes:
            self.state.active_genes.append(gene.id)

        # Apply morphogen decay
        for morphogen in self.genome.morphogens:
            if morphogen.source_gene == gene.id:
                self.env_manager.apply_decay(
                    pool_name,
                    morphogen.name,
                    morphogen.decay_rate,
                )

        logger.debug(f"Gene expressed: {gene.id}")

    def get_state(self) -> EmbryoState:
        """Get the current embryo state."""
        return self.state

    def get_status(self) -> dict:
        """Get detailed status as a dictionary."""
        cell_state = self.env_manager.get_cell_state(self._cell_id)
        return {
            "genome_id": self.genome.id,
            "genome_name": self.genome.name,
            "output_dir": str(self.output_dir),
            "status": self.state.status,
            "current_stage": self.state.current_stage,
            "completed_stages": self.state.completed_stages,
            "active_genes": self.state.active_genes,
            "cell_state": cell_state,
            "error": self.state.error,
        }

    def cleanup(self) -> None:
        """Clean up resources."""
        try:
            self.env_manager.clear_all()
            logger.info("Zygote cleanup completed")
        except Exception as e:
            logger.error(f"Cleanup error: {e}")
