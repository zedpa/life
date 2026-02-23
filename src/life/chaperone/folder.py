"""Chaperone module - Code testing and feedback loop."""

import logging
import subprocess
import sys
from pathlib import Path
from typing import Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class StatusType(Enum):
    """Test execution status."""
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"

    def __test__(self):
        """Prevent pytest from collecting this class."""
        return False


# Public alias for external use
TestStatus = StatusType


@dataclass
class TestResultData:
    """Result of a single test execution."""

    test_name: str
    status: StatusType
    duration_ms: int = 0
    output: str = ""
    error_message: Optional[str] = None
    file_path: Optional[Path] = None

    def __test__(self):
        """Prevent pytest from collecting this class."""
        return False


# Public alias for external use
TestResult = TestResultData


@dataclass
class ChaperoneReport:
    """Complete report from chaperone testing."""

    genome_id: str
    total_tests: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration_ms: int = 0
    results: list[TestResult] = field(default_factory=list)
    coverage: Optional[float] = None
    feedback: list[str] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        """Calculate success rate."""
        if self.total_tests == 0:
            return 0.0
        return self.passed / self.total_tests

    @property
    def all_passed(self) -> bool:
        """Check if all tests passed."""
        return self.failed == 0 and self.errors == 0


class Chaperone:
    """
    The Chaperone monitors and tests generated code.

    Like molecular chaperones that ensure proper protein folding,
    this module ensures generated code is correct by:
    - Running tests
    - Collecting feedback
    - Requesting fixes when needed

    Key responsibilities:
    - Discover and run tests
    - Collect and analyze test results
    - Generate feedback for fixes
    - Track code quality metrics
    """

    def __init__(
        self,
        project_dir: str | Path,
        test_dir: Optional[str | Path] = None,
        python_executable: Optional[str] = None,
    ):
        """
        Initialize the Chaperone.

        Args:
            project_dir: Root directory of the generated project
            test_dir: Optional test directory (defaults to project_dir/tests)
            python_executable: Python executable to use (defaults to current)
        """
        self.project_dir = Path(project_dir)
        self.test_dir = test_dir if test_dir else self.project_dir / "tests"
        self.python_executable = python_executable or sys.executable

        # Test history
        self._test_history: list[ChaperoneReport] = []

        logger.info(f"Chaperone initialized for project: {project_dir}")

    def fold(self, genome_id: str = "unknown") -> ChaperoneReport:
        """
        Run all tests and generate a report.

        The term "fold" refers to the process of ensuring code
        is properly structured (like protein folding).

        Args:
            genome_id: ID of the genome being tested

        Returns:
            ChaperoneReport with test results
        """
        start_time = datetime.now()
        logger.info(f"Starting chaperone folding for genome: {genome_id}")

        report = ChaperoneReport(genome_id=genome_id)

        # Discover tests
        test_files = self._discover_tests()
        logger.debug(f"Discovered {len(test_files)} test files")

        # Run each test file
        for test_file in test_files:
            results = self._run_test_file(test_file)
            report.results.extend(results)

        # Aggregate results
        self._aggregate_results(report)

        # Calculate duration
        report.duration_ms = int(
            (datetime.now() - start_time).total_seconds() * 1000
        )

        # Generate feedback
        self._generate_feedback(report)

        # Store in history
        self._test_history.append(report)

        logger.info(
            f"Chaperone folding complete: {report.passed}/{report.total_tests} passed"
        )

        return report

    def _discover_tests(self) -> list[Path]:
        """Discover test files in the test directory."""
        test_files = []

        if not self.test_dir.exists():
            logger.warning(f"Test directory not found: {self.test_dir}")
            return test_files

        # Find all test_*.py and *_test.py files
        patterns = ["test_*.py", "*_test.py"]

        for pattern in patterns:
            test_files.extend(self.test_dir.glob(f"**/{pattern}"))

        return sorted(test_files)

    def _run_test_file(self, test_file: Path) -> list[TestResult]:
        """
        Run a single test file.

        Args:
            test_file: Path to the test file

        Returns:
            List of TestResult for each test in the file
        """
        results = []

        try:
            # Run pytest on the file
            cmd = [
                self.python_executable,
                "-m",
                "pytest",
                str(test_file),
                "-v",
                "--tb=short",
                "--resultlog=/dev/null",  # Suppress result log
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300,  # 5 minute timeout
                cwd=str(self.project_dir),
            )

            # Parse output
            file_results = self._parse_pytest_output(
                result.stdout, result.stderr, test_file
            )
            results.extend(file_results)

        except subprocess.TimeoutExpired:
            results.append(
                TestResult(
                    test_name=str(test_file),
                    status=TestStatus.ERROR,
                    error_message="Test execution timed out",
                )
            )
        except Exception as e:
            results.append(
                TestResult(
                    test_name=str(test_file),
                    status=TestStatus.ERROR,
                    error_message=str(e),
                )
            )

        return results

    def _parse_pytest_output(
        self, stdout: str, stderr: str, test_file: Path
    ) -> list[TestResult]:
        """Parse pytest output to extract individual test results."""
        results = []

        # Parse test status lines
        for line in stdout.split("\n"):
            if "::" in line and ("PASSED" in line or "FAILED" in line or "SKIPPED" in line):
                parts = line.split("::")
                if len(parts) >= 2:
                    test_name = parts[-1].split()[0]

                    if "PASSED" in line:
                        status = TestStatus.PASSED
                    elif "FAILED" in line:
                        status = TestStatus.FAILED
                    elif "SKIPPED" in line:
                        status = TestStatus.SKIPPED
                    else:
                        continue

                    results.append(
                        TestResult(
                            test_name=test_name,
                            status=status,
                            file_path=test_file,
                            output=line,
                        )
                    )

        # If no individual tests found, treat the whole file as one test
        if not results:
            if "passed" in stdout.lower() or "no tests ran" in stdout.lower():
                status = TestStatus.PASSED
            elif "failed" in stdout.lower():
                status = TestStatus.FAILED
            else:
                status = TestStatus.ERROR

            results.append(
                TestResult(
                    test_name=test_file.name,
                    status=status,
                    file_path=test_file,
                    output=stdout,
                    error_message=stderr if status == TestStatus.ERROR else None,
                )
            )

        return results

    def _aggregate_results(self, report: ChaperoneReport) -> None:
        """Aggregate individual test results into the report."""
        report.total_tests = len(report.results)
        report.passed = sum(
            1 for r in report.results if r.status == TestStatus.PASSED
        )
        report.failed = sum(
            1 for r in report.results if r.status == TestStatus.FAILED
        )
        report.errors = sum(
            1 for r in report.results if r.status == TestStatus.ERROR
        )
        report.skipped = sum(
            1 for r in report.results if r.status == TestStatus.SKIPPED
        )
        report.duration_ms = sum(r.duration_ms for r in report.results)

    def _generate_feedback(self, report: ChaperoneReport) -> None:
        """Generate feedback based on test results."""
        feedback = []

        if report.all_passed:
            feedback.append("All tests passed. Code quality looks good!")
        else:
            if report.failed > 0:
                feedback.append(
                    f"{report.failed} test(s) failed. Review failing tests."
                )

            if report.errors > 0:
                feedback.append(
                    f"{report.errors} test(s) had errors. Check test configuration."
                )

            if report.skipped > 0:
                feedback.append(
                    f"{report.skipped} test(s) were skipped."
                )

            if report.success_rate < 0.5:
                feedback.append(
                    "Success rate below 50%. Consider regenerating code."
                )

        # Add specific error messages
        for result in report.results:
            if result.status == TestStatus.FAILED and result.error_message:
                feedback.append(f"  - {result.test_name}: {result.error_message}")

        report.feedback = feedback

    def refold(
        self,
        genome_id: str = "unknown",
        failed_tests_only: bool = True,
    ) -> ChaperoneReport:
        """
        Re-run tests (for iterative fixing).

        Args:
            genome_id: ID of the genome being tested
            failed_tests_only: If True, only re-run previously failed tests

        Returns:
            New ChaperoneReport
        """
        if failed_tests_only and self._test_history:
            # Get failed tests from last run
            last_report = self._test_history[-1]
            failed_tests = [
                r for r in last_report.results
                if r.status in (TestStatus.FAILED, TestStatus.ERROR)
            ]

            if failed_tests:
                logger.info(f"Re-running {len(failed_tests)} failed tests")
                # Re-run specific tests
                return self._run_specific_tests(failed_tests, genome_id)

        return self.fold(genome_id)

    def _run_specific_tests(
        self,
        failed_tests: list[TestResult],
        genome_id: str,
    ) -> ChaperoneReport:
        """Run specific failed tests."""
        start_time = datetime.now()
        report = ChaperoneReport(genome_id=genome_id)

        for test_result in failed_tests:
            if test_result.file_path:
                # Re-run the test file
                results = self._run_test_file(test_result.file_path)
                report.results.extend(results)

        self._aggregate_results(report)
        report.duration_ms = int(
            (datetime.now() - start_time).total_seconds() * 1000
        )
        self._generate_feedback(report)
        self._test_history.append(report)

        return report

    def get_history(self) -> list[ChaperoneReport]:
        """Get the test history."""
        return self._test_history.copy()

    def get_last_report(self) -> Optional[ChaperoneReport]:
        """Get the most recent report."""
        if self._test_history:
            return self._test_history[-1]
        return None


class ChaperoneCycle:
    """
    Manages the test-fix-feedback cycle.

    This class orchestrates the iterative process of:
    1. Running tests (Chaperone.fold)
    2. Analyzing failures
    3. Requesting fixes
    4. Re-running tests
    """

    def __init__(
        self,
        chaperone: Chaperone,
        max_iterations: int = 3,
        min_success_rate: float = 0.8,
    ):
        """
        Initialize the chaperone cycle.

        Args:
            chaperone: Chaperone instance
            max_iterations: Maximum fix iterations
            min_success_rate: Minimum acceptable success rate
        """
        self.chaperone = chaperone
        self.max_iterations = max_iterations
        self.min_success_rate = min_success_rate

    def run(self, genome_id: str = "unknown") -> ChaperoneReport:
        """
        Run the complete test-fix cycle.

        Args:
            genome_id: ID of the genome

        Returns:
            Final ChaperoneReport
        """
        report = self.chaperone.fold(genome_id)

        iterations = 0
        while (
            not report.all_passed
            and report.success_rate < self.min_success_rate
            and iterations < self.max_iterations
        ):
            iterations += 1
            logger.info(
                f"Starting iteration {iterations}/{self.max_iterations}"
            )

            # In a full implementation, this would trigger
            # the Ribosome to fix the failing code

            # Re-run tests
            report = self.chaperone.refold(genome_id)

        return report
