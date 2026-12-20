"""Rules for the GitHub Actions workflows under .github/workflows/."""

from pathlib import Path

import pytest
import yaml


WORKFLOWS = Path(__file__).parents[2] / ".github/workflows"


def _workflow(filename: str):
    return yaml.safe_load((WORKFLOWS / filename).read_text())


def _jobs(filename: str):
    return _workflow(filename)["jobs"]


def _triggers(filename: str):
    # YAML 1.1 reads the bare key `on` as the boolean True.
    return _workflow(filename)[True]


def _required_commands(job):
    return [
        step["run"]
        for step in job["steps"]
        if "run" in step and not step.get("continue-on-error", False)
    ]


def test_requires_every_job_when_reporting_ci() -> None:
    """The required CI check must wait for every PR job."""
    jobs = _jobs("ci.yml")

    actual = set(jobs["ci"]["needs"])

    expected = set(jobs) - {"ci"}
    assert actual == expected


def test_can_be_called_when_release_checks_reuse_ci() -> None:
    """release-checks.yml runs ci.yml as its baseline, so CI must be callable."""
    # Without the trigger, nothing fails until a release tag starts the
    # release workflow.
    actual = _triggers("ci.yml")

    assert "workflow_call" in actual


def test_enforces_coverage_when_checking_a_pull_request() -> None:
    """The coverage minimum fails the PR, not main after the merge."""
    core = _jobs("ci.yml")["core"]

    actual = [
        step.get("if", "")
        for step in core["steps"]
        if step.get("run", "").startswith("pixi run -e py312 test-cov")
    ]

    assert len(actual) == 1
    assert "event_name" not in actual[0]


def test_builds_without_uploading_when_checking_a_pull_request() -> None:
    """CI verifies the packages but leaves the `dist` artifact to the release."""
    # A release runs CI inside release-checks.yml; a second `dist` upload in
    # the same run would fail.
    packages = _jobs("ci.yml")["packages"]

    actual = (packages["uses"], packages["with"])

    expected = ("./.github/workflows/release-artifacts.yml", {"upload": False})
    assert actual == expected


def test_verifies_each_plugin_once_when_checking_a_pull_request() -> None:
    """The PR matrix has one entry per plugin without a Python version axis."""
    plugins = _jobs("ci.yml")["plugins"]

    actual = plugins["strategy"]["matrix"]

    expected = {"plugin": ["pandas", "pickle", "polars", "pyarrow"]}
    assert actual == expected


@pytest.mark.parametrize("filename", ["release.yml", "pre-release-test.yml"])
def test_uses_the_same_checks_when_rehearsing_or_publishing(filename: str) -> None:
    """Both release entry points run the shared compatibility suite."""
    jobs = _jobs(filename)

    actual = jobs["checks"]["uses"]

    expected = "./.github/workflows/release-checks.yml"
    assert actual == expected


def test_requires_integration_when_checking_a_release() -> None:
    """A failed backend integration test must block publication."""
    integration = _jobs("release-checks.yml")["integration"]

    actual = _required_commands(integration)

    assert "pixi run -e integration test-integration" in actual
    assert not integration.get("continue-on-error", False)


def test_includes_baseline_when_checking_a_release() -> None:
    """The release suite includes the Python 3.12 checks from CI."""
    jobs = _jobs("release-checks.yml")

    actual = jobs["baseline"]["uses"]

    expected = "./.github/workflows/ci.yml"
    assert actual == expected


@pytest.mark.parametrize("job", ["test", "test-plugin"])
def test_adds_newer_python_versions_when_checking_a_release(job: str) -> None:
    """The Linux compatibility matrix supplements the Python 3.12 baseline."""
    matrix = _jobs("release-checks.yml")[job]["strategy"]["matrix"]

    actual = set(matrix["python-version"])

    expected = {"13", "14"}
    assert actual == expected


def test_checks_dependency_floors_when_releasing_pandas() -> None:
    """Releases verify the oldest supported pandas and PyArrow versions."""
    matrix = _jobs("release-checks.yml")["test-plugin"]["strategy"]["matrix"]

    actual = matrix["include"]

    expected = {"plugin": "pandas", "python-version": "12", "floor": "-floor"}
    assert expected in actual


def test_runs_weekly_when_no_release_is_made() -> None:
    """The full release checks also run on a schedule between releases."""
    actual = _triggers("pre-release-test.yml")

    assert "schedule" in actual
    assert "workflow_dispatch" in actual


def test_covers_non_linux_platforms_when_checking_portability() -> None:
    """The portability suite covers macOS and Windows on each supported Python."""
    job = _jobs("release-checks.yml")["portable-json"]

    actual = job["strategy"]["matrix"]

    expected = {
        "os": ["macos-latest", "windows-latest"],
        "python-version": ["12", "13", "14"],
    }
    assert actual == expected


def test_requires_both_release_gates_when_publishing() -> None:
    """Publishing waits for both release gates to succeed."""
    jobs = _jobs("release.yml")

    actual = set(jobs["publish"]["needs"])

    expected = {"artifacts", "checks"}
    assert actual == expected
