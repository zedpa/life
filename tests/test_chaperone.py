"""Tests for chaperone module."""

import pytest
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.life.chaperone.folder import (
    Chaperone,
    ChaperoneCycle,
    TestStatus,
    TestResult,
    ChaperoneReport,
)


@pytest.fixture
def temp_project_dir():
    """Create a temporary project directory."""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir)


@pytest.fixture
def sample_test_file(temp_project_dir):
    """Create a sample test file."""
    test_dir = temp_project_dir / "tests"
    test_dir.mkdir(exist_ok=True)

    test_file = test_dir / "test_sample.py"
    test_file.write_text("""
def test_pass():
    assert True

def test_fail():
    assert False
""")
    return test_file


class TestTestStatus:
    """Tests for TestStatus enum."""

    def test_status_values(self):
        """Test TestStatus enum values."""
        assert TestStatus.PENDING.value == "pending"
        assert TestStatus.RUNNING.value == "running"
        assert TestStatus.PASSED.value == "passed"
        assert TestStatus.FAILED.value == "failed"
        assert TestStatus.ERROR.value == "error"
        assert TestStatus.SKIPPED.value == "skipped"


class TestTestResult:
    """Tests for TestResult dataclass."""

    def test_create_passed_result(self):
        """Test creating a passed test result."""
        result = TestResult(
            test_name="test_pass",
            status=TestStatus.PASSED,
            duration_ms=100,
        )

        assert result.test_name == "test_pass"
        assert result.status == TestStatus.PASSED
        assert result.error_message is None

    def test_create_failed_result(self):
        """Test creating a failed test result."""
        result = TestResult(
            test_name="test_fail",
            status=TestStatus.FAILED,
            error_message="AssertionError: assert False",
        )

        assert result.status == TestStatus.FAILED
        assert "AssertionError" in result.error_message


class TestChaperoneReport:
    """Tests for ChaperoneReport dataclass."""

    def test_create_report(self):
        """Test creating a ChaperoneReport."""
        report = ChaperoneReport(genome_id="genome_test")

        assert report.genome_id == "genome_test"
        assert report.total_tests == 0
        assert report.success_rate == 0.0
        assert report.all_passed is True

    def test_success_rate_calculation(self):
        """Test success rate calculation."""
        report = ChaperoneReport(
            genome_id="genome_test",
            total_tests=10,
            passed=8,
            failed=2,
        )

        assert report.success_rate == 0.8

    def test_all_passed_true(self):
        """Test all_passed when no failures."""
        report = ChaperoneReport(
            genome_id="genome_test",
            total_tests=5,
            passed=5,
            failed=0,
            errors=0,
        )

        assert report.all_passed is True

    def test_all_passed_false(self):
        """Test all_passed when there are failures."""
        report = ChaperoneReport(
            genome_id="genome_test",
            total_tests=5,
            passed=4,
            failed=1,
        )

        assert report.all_passed is False

    def test_all_passed_false_with_errors(self):
        """Test all_passed when there are errors."""
        report = ChaperoneReport(
            genome_id="genome_test",
            total_tests=5,
            passed=5,
            errors=1,
        )

        assert report.all_passed is False


class TestChaperone:
    """Tests for Chaperone class."""

    def test_chaperone_initialization(self, temp_project_dir):
        """Test Chaperone initialization."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        assert chaperone.project_dir == temp_project_dir
        assert chaperone.test_dir == temp_project_dir / "tests"
        assert len(chaperone._test_history) == 0

    def test_chaperone_with_custom_test_dir(self, temp_project_dir):
        """Test Chaperone with custom test directory."""
        custom_test_dir = temp_project_dir / "custom_tests"
        custom_test_dir.mkdir()

        chaperone = Chaperone(
            project_dir=temp_project_dir,
            test_dir=custom_test_dir,
        )

        assert chaperone.test_dir == custom_test_dir

    def test_discover_tests(self, temp_project_dir, sample_test_file):
        """Test test discovery."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        test_files = chaperone._discover_tests()

        assert len(test_files) == 1
        assert sample_test_file in test_files

    def test_discover_tests_no_directory(self, temp_project_dir):
        """Test discovery when test directory doesn't exist."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        test_files = chaperone._discover_tests()

        assert len(test_files) == 0

    def test_fold_no_tests(self, temp_project_dir):
        """Test folding when no tests exist."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        report = chaperone.fold(genome_id="genome_empty")

        assert report.genome_id == "genome_empty"
        assert report.total_tests == 0
        assert report.all_passed is True

    @patch("subprocess.run")
    def test_run_test_file(self, mock_run, temp_project_dir, sample_test_file):
        """Test running a test file."""
        # Mock subprocess output
        mock_result = MagicMock()
        mock_result.stdout = "test_pass PASSED\\ntest_fail FAILED"
        mock_result.stderr = ""
        mock_run.return_value = mock_result

        chaperone = Chaperone(project_dir=temp_project_dir)
        results = chaperone._run_test_file(sample_test_file)

        assert len(results) > 0

    def test_parse_pytest_output(self, temp_project_dir):
        """Test parsing pytest output."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        stdout = """
tests/test_sample.py::test_pass PASSED
tests/test_sample.py::test_fail FAILED
"""
        test_file = temp_project_dir / "test_sample.py"
        results = chaperone._parse_pytest_output(stdout, "", test_file)

        assert len(results) == 2
        assert results[0].status == TestStatus.PASSED
        assert results[1].status == TestStatus.FAILED

    def test_parse_pytest_output_no_tests(self, temp_project_dir):
        """Test parsing output with no tests."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        stdout = "no tests ran"
        test_file = temp_project_dir / "test_empty.py"
        results = chaperone._parse_pytest_output(stdout, "", test_file)

        assert len(results) == 1
        assert results[0].status == TestStatus.PASSED

    def test_aggregate_results(self, temp_project_dir):
        """Test result aggregation."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        report = ChaperoneReport(genome_id="genome_test")
        report.results = [
            TestResult("test_1", TestStatus.PASSED),
            TestResult("test_2", TestStatus.PASSED),
            TestResult("test_3", TestStatus.FAILED),
            TestResult("test_4", TestStatus.SKIPPED),
        ]

        chaperone._aggregate_results(report)

        assert report.total_tests == 4
        assert report.passed == 2
        assert report.failed == 1
        assert report.skipped == 1

    def test_generate_feedback_all_passed(self, temp_project_dir):
        """Test feedback generation for passing tests."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        report = ChaperoneReport(
            genome_id="genome_test",
            total_tests=3,
            passed=3,
        )

        chaperone._generate_feedback(report)

        assert len(report.feedback) > 0
        assert any("passed" in f.lower() for f in report.feedback)

    def test_generate_feedback_with_failures(self, temp_project_dir):
        """Test feedback generation with failures."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        report = ChaperoneReport(
            genome_id="genome_test",
            total_tests=5,
            passed=3,
            failed=2,
        )

        chaperone._generate_feedback(report)

        assert any("failed" in f.lower() for f in report.feedback)

    def test_get_history(self, temp_project_dir):
        """Test getting test history."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        # Run fold twice
        chaperone.fold("genome_1")
        chaperone.fold("genome_2")

        history = chaperone.get_history()

        assert len(history) == 2

    def test_get_last_report(self, temp_project_dir):
        """Test getting last report."""
        chaperone = Chaperone(project_dir=temp_project_dir)

        report1 = chaperone.fold("genome_1")
        report2 = chaperone.fold("genome_2")

        last_report = chaperone.get_last_report()

        assert last_report is not None
        assert last_report.genome_id == "genome_2"


class TestChaperoneCycle:
    """Tests for ChaperoneCycle class."""

    def test_cycle_initialization(self, temp_project_dir):
        """Test ChaperoneCycle initialization."""
        chaperone = Chaperone(project_dir=temp_project_dir)
        cycle = ChaperoneCycle(
            chaperone=chaperone,
            max_iterations=5,
            min_success_rate=0.9,
        )

        assert cycle.max_iterations == 5
        assert cycle.min_success_rate == 0.9

    @patch.object(Chaperone, "fold")
    def test_cycle_run_all_passed(self, mock_fold, temp_project_dir):
        """Test cycle when all tests pass."""
        mock_report = MagicMock()
        mock_report.all_passed = True
        mock_report.success_rate = 1.0
        mock_fold.return_value = mock_report

        chaperone = Chaperone(project_dir=temp_project_dir)
        cycle = ChaperoneCycle(chaperone=chaperone)

        result = cycle.run("genome_test")

        # Should only call fold once (no iterations needed)
        assert mock_fold.call_count == 1

    @patch.object(Chaperone, "fold")
    @patch.object(Chaperone, "refold")
    def test_cycle_run_with_iterations(
        self, mock_refold, mock_fold, temp_project_dir
    ):
        """Test cycle requiring iterations."""
        # First fold fails
        mock_report_fail = MagicMock()
        mock_report_fail.all_passed = False
        mock_report_fail.success_rate = 0.5

        # Second fold (refold) passes
        mock_report_pass = MagicMock()
        mock_report_pass.all_passed = True
        mock_report_pass.success_rate = 1.0

        mock_fold.return_value = mock_report_fail
        mock_refold.return_value = mock_report_pass

        chaperone = Chaperone(project_dir=temp_project_dir)
        cycle = ChaperoneCycle(chaperone=chaperone, max_iterations=3)

        result = cycle.run("genome_test")

        assert mock_fold.call_count == 1
        assert mock_refold.call_count >= 1
