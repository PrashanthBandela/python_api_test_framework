import argparse
import copy
import time

from kubernetes import client, config


class CronJobRunner:
    """Run and inspect one-off Jobs created from existing CronJobs."""

    def __init__(self, batch_api=None, core_api=None, in_cluster=False, context=None):
        if (batch_api is None) != (core_api is None):
            raise ValueError("Provide both Kubernetes APIs or neither")
        if batch_api is None:
            if in_cluster:
                if context:
                    raise ValueError("A kubeconfig context cannot be used in-cluster")
                config.load_incluster_config()
            else:
                config.load_kube_config(context=context)
            batch_api = client.BatchV1Api()
            core_api = client.CoreV1Api()
        self.batch_api = batch_api
        self.core_api = core_api

    def create_job_from_cron(self, cronjob_name, namespace, job_name, replacement=None):
        cronjob = self.batch_api.read_namespaced_cron_job(
            name=cronjob_name, namespace=namespace
        )
        template = cronjob.spec.job_template
        spec = copy.deepcopy(template.spec)
        if replacement is not None:
            if not replacement:
                raise ValueError("The command replacement cannot be empty")
            containers = spec.template.spec.containers
            command = containers[0].command if containers else None
            if not command or not any("##JOB_NAME##" in part for part in command):
                raise ValueError("First container command has no ##JOB_NAME## placeholder")
            containers[0].command = [
                part.replace("##JOB_NAME##", replacement) for part in command
            ]
        metadata = template.metadata
        job = client.V1Job(
            api_version="batch/v1",
            kind="Job",
            metadata=client.V1ObjectMeta(
                name=job_name,
                labels=copy.deepcopy(metadata.labels) if metadata else None,
                annotations=copy.deepcopy(metadata.annotations) if metadata else None,
            ),
            spec=spec,
        )
        return self.batch_api.create_namespaced_job(namespace=namespace, body=job)

    def wait_for_job_completion(self, job_name, namespace, timeout=1200, interval=10):
        if timeout <= 0 or interval <= 0:
            raise ValueError("timeout and interval must be positive")
        deadline = time.monotonic() + timeout
        while True:
            status = self.batch_api.read_namespaced_job(
                name=job_name, namespace=namespace
            ).status
            for condition in status.conditions or []:
                if condition.status == "True" and condition.type == "Complete":
                    return
                if condition.status == "True" and condition.type == "Failed":
                    raise RuntimeError(
                        f"Job {namespace}/{job_name} failed: "
                        f"{condition.reason or condition.message or 'unknown reason'}"
                    )
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Job {namespace}/{job_name} did not complete in time")
            time.sleep(min(interval, remaining))

    def get_pods_for_job(self, job_name, namespace):
        pods = self.core_api.list_namespaced_pod(
            namespace=namespace, label_selector=f"job-name={job_name}"
        )
        return [pod.metadata.name for pod in pods.items]

    def get_logs_for_job(self, job_name, namespace):
        logs = {}
        pod_names = self.get_pods_for_job(job_name, namespace)
        if not pod_names:
            raise RuntimeError(f"No pods found for Job {namespace}/{job_name}")
        for pod_name in pod_names:
            pod = self.core_api.read_namespaced_pod(name=pod_name, namespace=namespace)
            for container in pod.spec.containers:
                logs[(pod_name, container.name)] = self.core_api.read_namespaced_pod_log(
                    name=pod_name, namespace=namespace, container=container.name
                )
        return logs

    def run_job_from_cron(
        self, cronjob_name, namespace, job_name, replacement=None, timeout=1200, interval=10
    ):
        if timeout <= 0 or interval <= 0:
            raise ValueError("timeout and interval must be positive")
        self.create_job_from_cron(cronjob_name, namespace, job_name, replacement)
        self.wait_for_job_completion(job_name, namespace, timeout, interval)


def main():
    parser = argparse.ArgumentParser(description="Run an existing Kubernetes CronJob once")
    parser.add_argument("--cronjob", required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--replacement", help="Value for ##JOB_NAME## in the first command")
    parser.add_argument("--timeout", type=int, default=1200)
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--context")
    parser.add_argument("--in-cluster", action="store_true")
    args = parser.parse_args()
    runner = CronJobRunner(in_cluster=args.in_cluster, context=args.context)
    runner.run_job_from_cron(
        args.cronjob, args.namespace, args.job, args.replacement, args.timeout, args.interval
    )
    print(f"Job {args.namespace}/{args.job} completed")


if __name__ == "__main__":
    main()
