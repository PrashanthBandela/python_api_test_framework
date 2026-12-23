<div align="center">

# Fruit Shop API Test Framework

**Readable API tests. Reusable building blocks. Actionable reports.**

A Python and pytest framework for testing the [Predic8 Fruit Shop API](https://api.predic8.de/api-docs/ui/fruit-shop-api-v2-2-0).

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![pytest](https://img.shields.io/badge/pytest-7--9-blue)
![API](https://img.shields.io/badge/OpenAPI-3.0.3-green)
![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF)

### [VIEW THE LIVE ALLURE REPORT](https://prashanthbandela.github.io/python_api_test_framework/)

[![View Allure report](https://img.shields.io/badge/VIEW_LIVE-ALLURE_REPORT-FF6B35?style=for-the-badge&logo=githubpages&logoColor=white)](https://prashanthbandela.github.io/python_api_test_framework/)

</div>

## Prerequisites

- Python 3.10 or later and pip.
- Network access to `https://api.predic8.de` for live tests.
- An authorized, disposable target if using a different base URL.

## Getting started

Run these commands from the `python_api_test_framework` directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -m "not api"
```

The default command runs the local framework, authentication, and Kubernetes
tests without calling the Fruit Shop API. Use the examples below to run a
specific test area, opt into live API tests, or save a machine-readable report:

| Goal | Command |
| --- | --- |
| Run all local tests | `python -m pytest -m "not api"` |
| Run one API area against dev | `python -m pytest tests\test_products_api.py -m api --tags=dev` |
| Run live tests against preprod | `$env:ENVIRONMENT = "preprod"` then `python -m pytest -m api --tags=preprod` |
| Save JUnit results | `New-Item -ItemType Directory -Force reports | Out-Null; python -m pytest -m "not api" --junitxml=reports\results.xml` |
| Save Allure results | `python -m pytest -m "not api" --alluredir=reports\allure-results` |

For live tests, copy `tests\.secrets_env.example` to `tests\.secrets_env`
and set `BASE_URL` if needed. Process environment variables take precedence
over the file. Environment-specific settings such as `BASE_URL_DEV` take
precedence over `BASE_URL`.

```powershell
$env:ENVIRONMENT = "dev"
python -m pytest -m api --tags=dev
```

The default example points to `https://api.predic8.de/shop/v2`. Live tests are
marked `api` and tagged `dev` and `preprod`; `pytest` without a marker runs
them too. `ENVIRONMENT` accepts `dev`, `preprod`, or `prod` and defaults to
`dev`. The mutating API suite is not tagged for production.

**Live tests modify shared data.** Product fixtures create unique products and
delete them during teardown; failed creation or cleanup may require manual
intervention. The API has no vendor or order delete operation: tests create a
vendor and an order that remain until the service resets. Orders are canceled
when possible. Never run these tests against production or an unauthorized
environment.

## API contract and coverage

The [Swagger UI](https://api.predic8.de/api-docs/ui/fruit-shop-api-v2-2-0)
and [published OpenAPI document](https://api.predic8.de/api-docs/fruit-shop-api-v2-2-0)
describe version 2.2.0. `fruit-shop-openapi.yaml` is a local snapshot of that
document. The suite covers every documented operation with positive and
negative cases across overview, products, vendors, customers, and orders.

| Test module | Coverage |
| --- | --- |
| `test_overview_api.py` | API overview, documentation endpoints, and supported methods |
| `test_products_api.py` | Product lifecycle, invalid requests, and product images |
| `test_vendors_api.py` | Vendor lifecycle and invalid requests |
| `test_customers_api.py` | Customer details, customer orders, and invalid requests |
| `test_orders_api.py` | Order purchase, cancellation, and invalid requests |
| `test_framework.py`, `test_authentication.py` | Local framework behavior, configuration, and authentication modes |
| `test_kubernetes_jobs.py` | Kubernetes Job creation, completion, timeout, and log handling |

The product-image upload success test requires `FRUIT_SHOP_IMAGE_USERNAME`
and `FRUIT_SHOP_IMAGE_PASSWORD`; it skips when neither is configured. The
image retrieval test defaults to product `1`; override with
`FRUIT_SHOP_IMAGE_PRODUCT_ID` if your target uses another product with an image.

The published `/swagger-ui` operation currently returns 404 on Predic8 even
though the separately hosted Swagger UI works. Its test is marked expected
failure only for that known live response. Predic8 currently returns an empty
list for orders of a nonexistent customer, so the negative case for that
operation uses an invalid customer ID rather than assuming a 404.

## Architecture

```mermaid
flowchart LR
    Tests["pytest: overview, products, vendors, customers, orders"] --> Fixtures["Shared fixtures and test data"]
    Tests --> Product["Product controller"]
    Tests --> HTTP["Reusable HTTP client"]
    Product --> HTTP
    Fixtures --> Config["Environment / .secrets_env"]
    Config --> Auth["Authentication configuration"]
    Auth --> HTTP
    HTTP --> API["Fruit Shop API v2"]
    Contract["OpenAPI snapshot and Swagger UI"] -. describes .-> API
    Tests --> Reports["JUnit XML / Allure reports"]
    CI["GitHub Actions"] --> Tests
    K8s["Optional Kubernetes Job runner"] --> Cluster["Authorized cluster"]
```

| Path | Purpose |
| --- | --- |
| `controllers/` | HTTP transport, product endpoints, authentication, and Kubernetes runner |
| `helpers/` | Product data and identifier helpers |
| `tests/test_*_api.py` | Positive and negative tests grouped by API area |
| `tests/fruit_shop.py` | Shared API fixtures and lifecycle helpers |
| `fruit-shop-openapi.yaml` | Published OpenAPI snapshot |
| `.github/workflows/` | API test and manually triggered Kubernetes Job workflows |

## Authentication and configuration

`AUTH_TYPE=none` is suitable for the public read/write API. Other supported
values are `bearer` (`API_TOKEN`), `basic` (`BASIC_USERNAME`,
`BASIC_PASSWORD`), `api_key` (`API_KEY_HEADER`, `API_KEY`),
`oauth_client_credentials` (`OAUTH_TOKEN_URL`, `OAUTH_CLIENT_ID`,
`OAUTH_CLIENT_SECRET`), `oauth_password` (also `OAUTH_USERNAME`,
`OAUTH_PASSWORD`), and `mtls` (`TLS_CLIENT_CERT`, `TLS_CLIENT_KEY`). Optional
OAuth settings include `OAUTH_SCOPE` and `OAUTH_CLIENT_AUTH_METHOD` (`body` or
`basic`). Client certificate paths can be used with other auth modes.
Authenticated URLs require HTTPS. Keep credentials in the ignored
`tests\.secrets_env` file or environment variables, never in source control.

Image upload uses its own Basic credentials, supplied separately from the
general API authentication. The CI integration job obtains them from the
`FRUIT_SHOP_IMAGE_USERNAME` and `FRUIT_SHOP_IMAGE_PASSWORD` secrets.

## Kubernetes and CI

The optional Kubernetes runner creates a Job from an existing CronJob and
waits for its terminal condition. It does not delete the Job:

```powershell
python -m controllers.kubernetes_jobs --namespace test-namespace `
  --cronjob existing-cronjob --job unique-test-job --replacement example-task
```

Use an authorized disposable namespace and kubeconfig. `--replacement`
requires `##JOB_NAME##` in the first container command; omit it to leave the
command unchanged. Use `--context` or `--in-cluster` as appropriate.

### GitHub Actions workflows

[`api-tests.yml`](.github/workflows/api-tests.yml) runs on pushes, pull requests,
manual dispatch, and reusable-workflow calls:

| Job | Purpose |
| --- | --- |
| `non-api-tests` | Run tests not marked `api` (`pytest -m "not api"`); the marker does not itself enforce network isolation. |
| `integration-api-tests` | Run `api`-marked tests for the selected environment after non-API tests succeed. |
| `generate-allure-report` | Merge available results and record both job outcomes, even after failures or skips. |
| `deploy-allure-report` | Publish the report on default-branch pushes or manual runs. |

Integration tests run only when `run_api` is enabled on a manual or reusable
run; `environment_tag` selects `dev` or `preprod` and defaults to `dev`.
Choose **Actions → API tests → Run workflow** to opt in. Configure target URLs
and authentication in the `integration` environment, including
`BASE_URL_PREPROD` for preprod, and approve the job if required. Reusable
callers set the inputs and pass any required secrets. Live tests modify data.

The workflow uploads `non-api-test-report` and `api-test-report` JUnit/Allure
results when available, plus a generated `allure-report`. A skipped or failed
job may mean the report is incomplete. Pull requests and reusable calls never
deploy. For default-branch publishing, enable **Settings → Pages → Build and
deployment → Source: GitHub Actions**. The [live report](https://prashanthbandela.github.io/python_api_test_framework/)
works after the first successful deployment.

[`kubernetes-job.yml`](.github/workflows/kubernetes-job.yml) is manually
triggered via **Actions → Run a Kubernetes CronJob once**. Supply the namespace,
existing CronJob name, unique new Job name, and optional placeholder
replacement. Store the kubeconfig in the `integration` environment secret
`KUBECONFIG_CONTENT`; the workflow creates the Job, waits for completion, and
removes the temporary credentials. It does not delete the created Job.

GitHub Pages reports can be public and may contain test output or attachments.
Only publish results that are safe to disclose; avoid sensitive targets and
credentials in test output. If image upload credentials are absent, that
individual test is skipped, independently of the integration job.
