from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from kubernetes import client

from controllers.kubernetes_jobs import CronJobRunner


@pytest.fixture
def runner():
    return CronJobRunner(batch_api=Mock(), core_api=Mock())


def job_status(*conditions, failed=0):
    return SimpleNamespace(status=SimpleNamespace(conditions=conditions, failed=failed))


def condition(kind, status="True"):
    return SimpleNamespace(type=kind, status=status, reason=None, message=None)


class TestKubernetesJobs:
    def test_create_job_copies_template_and_substitutes_command(self, runner):
        template = client.V1JobTemplateSpec(
            metadata=client.V1ObjectMeta(labels={"example": "test"}),
            spec=client.V1JobSpec(
                template=client.V1PodTemplateSpec(
                    spec=client.V1PodSpec(
                        restart_policy="Never",
                        containers=[client.V1Container(name="worker", command=["run", "##JOB_NAME##"])],
                    )
                )
            ),
        )
        runner.batch_api.read_namespaced_cron_job.return_value = SimpleNamespace(
            spec=SimpleNamespace(job_template=template)
        )
        runner.create_job_from_cron("scheduled", "test-ns", "test-job", "example")
        kwargs = runner.batch_api.create_namespaced_job.call_args.kwargs
        job = kwargs["body"]
        assert kwargs["namespace"] == "test-ns"
        assert job.metadata.name == "test-job"
        assert job.metadata.labels == {"example": "test"}
        assert job.spec.template.spec.containers[0].command == ["run", "example"]
        assert template.spec.template.spec.containers[0].command == ["run", "##JOB_NAME##"]

    def test_create_job_rejects_missing_placeholder(self, runner):
        container = SimpleNamespace(command=["run"])
        spec = SimpleNamespace(template=SimpleNamespace(spec=SimpleNamespace(containers=[container])))
        runner.batch_api.read_namespaced_cron_job.return_value = SimpleNamespace(
            spec=SimpleNamespace(job_template=SimpleNamespace(spec=spec, metadata=None))
        )
        with pytest.raises(ValueError, match="placeholder"):
            runner.create_job_from_cron("scheduled", "test-ns", "test-job", "example")
        runner.batch_api.create_namespaced_job.assert_not_called()

    def test_wait_ignores_retried_pod_failures(self, runner, monkeypatch):
        runner.batch_api.read_namespaced_job.side_effect = [
            job_status(failed=1),
            job_status(condition("Complete")),
        ]
        monkeypatch.setattr("controllers.kubernetes_jobs.time.sleep", lambda _: None)
        runner.wait_for_job_completion("job", "ns", timeout=1, interval=0.01)
        assert runner.batch_api.read_namespaced_job.call_count == 2

    def test_wait_reports_failure_and_timeout(self, runner, monkeypatch):
        runner.batch_api.read_namespaced_job.return_value = job_status(condition("Failed"))
        with pytest.raises(RuntimeError, match="failed"):
            runner.wait_for_job_completion("job", "ns")
        runner.batch_api.read_namespaced_job.return_value = job_status()
        ticks = iter([0, 2])
        monkeypatch.setattr("controllers.kubernetes_jobs.time.monotonic", lambda: next(ticks))
        with pytest.raises(TimeoutError):
            runner.wait_for_job_completion("job", "ns", timeout=1)

    def test_get_logs_for_all_containers(self, runner):
        runner.core_api.list_namespaced_pod.return_value = SimpleNamespace(
            items=[SimpleNamespace(metadata=SimpleNamespace(name="pod-1"))]
        )
        runner.core_api.read_namespaced_pod.return_value = SimpleNamespace(
            spec=SimpleNamespace(containers=[SimpleNamespace(name="app"), SimpleNamespace(name="sidecar")])
        )
        runner.core_api.read_namespaced_pod_log.side_effect = ["app log", "sidecar log"]
        assert runner.get_logs_for_job("job", "ns") == {
            ("pod-1", "app"): "app log", ("pod-1", "sidecar"): "sidecar log"
        }
        runner.core_api.list_namespaced_pod.assert_called_once_with(
            namespace="ns", label_selector="job-name=job"
        )

    def test_api_errors_are_not_suppressed(self, runner):
        runner.core_api.list_namespaced_pod.side_effect = RuntimeError("API error")
        with pytest.raises(RuntimeError, match="API error"):
            runner.get_logs_for_job("job", "ns")

    def test_missing_pods_are_reported(self, runner):
        runner.core_api.list_namespaced_pod.return_value = SimpleNamespace(items=[])
        with pytest.raises(RuntimeError, match="No pods"):
            runner.get_logs_for_job("job", "ns")

    def test_run_job_creates_then_waits(self, runner):
        runner.create_job_from_cron = Mock()
        runner.wait_for_job_completion = Mock()
        runner.run_job_from_cron("scheduled", "ns", "new-job", "task", 30, 2)
        runner.create_job_from_cron.assert_called_once_with("scheduled", "ns", "new-job", "task")
        runner.wait_for_job_completion.assert_called_once_with("new-job", "ns", 30, 2)

    def test_invalid_timeout_does_not_create_job(self, runner):
        with pytest.raises(ValueError, match="positive"):
            runner.run_job_from_cron("scheduled", "ns", "new-job", timeout=0)
        runner.batch_api.create_namespaced_job.assert_not_called()
