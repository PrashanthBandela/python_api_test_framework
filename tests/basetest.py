import os
from pathlib import Path

from dotenv import load_dotenv
import requests

from controllers.authentication import configure_authentication
from controllers.http_client import HttpClient


class BaseTest:
    def __init__(self, env_file=None):
        if env_file is None:
            env_file = Path(__file__).parent / ".secrets_env"
        load_dotenv(env_file, override=False)
        self.environment = os.getenv("ENVIRONMENT", "dev").lower()
        if self.environment not in {"dev", "preprod", "prod"}:
            raise ValueError("ENVIRONMENT must be dev, preprod, or prod")

    def setting(self, name):
        return os.getenv(f"{name}_{self.environment.upper()}") or os.getenv(name)

    def create_client(self):
        base_url = self.setting("BASE_URL")
        if not base_url:
            raise ValueError("Set BASE_URL to an authorized disposable test environment")
        session = requests.Session()
        client = None
        try:
            session.headers.update({"Accept": "application/json"})
            authenticated = configure_authentication(session, base_url, self.setting)
            client = HttpClient(base_url, session=session, follow_redirects=not authenticated)
            return client
        finally:
            if client is None:
                session.close()

    def trigger_cron_job(
        self, cronjob_name, namespace, job_name, replacement=None,
        timeout=1200, interval=10, in_cluster=False, context=None
    ):
        from controllers.kubernetes_jobs import CronJobRunner

        runner = CronJobRunner(in_cluster=in_cluster, context=context)
        runner.run_job_from_cron(
            cronjob_name, namespace, job_name, replacement, timeout, interval
        )
