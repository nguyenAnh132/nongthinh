# Nông Thịnh

**English** | [Tiếng Việt](README.vi.md)

Nông Thịnh is an agricultural platform connecting farmers and agricultural brands. It brings together rice disease diagnosis from images, a farming community, agricultural knowledge and product catalogs, and administration tools.

This monorepo contains an Angular web application and 11 independently built Java backend services.

## Features

- **Rice disease diagnosis:** submit images for ONNX inference, view diagnosis history, and manage model versions through the admin interface.
- **Farming community:** publish posts, comment, react, bookmark, share, and report content.
- **Agricultural catalog:** manage crop types, diseases, treatments, product categories, and products.
- **Brand operations:** register brands, review approval requests, and manage brand products.
- **Accounts and access:** Keycloak sign-in, registration completion, farmer and brand profiles, roles, and permissions.
- **Administration:** content moderation, users, system parameters, upload policies, email templates, notifications, and an optional observability dashboard.

## Technology

| Area | Stack |
| --- | --- |
| Web | Angular 21, TypeScript, NG-ZORRO, Tailwind CSS 4, RxJS |
| Backend | Java 21, Spring Boot, Spring Cloud Gateway, OpenFeign |
| Data | PostgreSQL, Spring Data JPA, Flyway, Redis |
| Identity | Keycloak, OAuth 2.0 / OpenID Connect, Spring Security |
| Events and notifications | Kafka, email, Server-Sent Events (SSE) |
| Diagnosis | ONNX Runtime |
| Brand approval workflow | Camunda 7 |
| Delivery | Docker, Docker Compose, Nginx, Jenkins |

Dependency versions are defined in each service's `pom.xml` and the frontend's [`package.json`](apps/web/nongthinh/package.json). The frontend container serves the Angular browser build with Nginx.

## Architecture

The browser calls the API Gateway under `/api/v1/`. The gateway routes requests to domain services, which use PostgreSQL for persistence and integrate with Keycloak, Redis, Kafka, and file storage as needed.

| Service | Responsibility |
| --- | --- |
| `api-gateway` | Public API routing |
| `auth-service` | Authentication, registration, sessions, and identity integration |
| `profile-service` | User and farmer profiles |
| `location-service` | Administrative location data |
| `bo-portal-service` | System configuration, upload policies, and admin observability |
| `notification-service` | Email templates, email history, and realtime notifications |
| `brand-service` | Brand registration and approval workflows |
| `file-service` | File uploads, storage, and retrieval |
| `agri-catalog-service` | Crops, diseases, treatments, products, and model metadata |
| `post-service` | Community posts, interactions, reports, and moderation |
| `rice-disease-diagnosis-service` | ONNX inference and diagnosis history |

```text
apps/web/nongthinh/   Angular application
services/            Independently built Maven services
ci/                  Jenkins pipelines and release tooling
deploy/dev/          Local development and isolated CV deployment tooling
deploy/batch/        Backend batch deployment
deploy/frontend/     Frontend deployment and Nginx configuration
docs/                API guides, operations notes, and demo data
```

## Development

### Prerequisites

- Node.js 24 and npm for frontend development, matching the frontend Docker build.
- JDK 21 for backend development; each service includes a Maven wrapper.
- Linux, Python 3.10+, Docker Engine with BuildKit, and Docker Compose for the provided development orchestrator.
- PostgreSQL, Redis, and a reachable Keycloak installation for a working application environment.

### Full development environment

The development orchestrator targets an existing shared infrastructure setup. By default, it expects Docker containers named `bear-dev-postgres` and `bear-dev-redis`, plus the Keycloak endpoint configured in the script. PostgreSQL and Redis must be reachable from application containers through the Docker host gateway. Prepare those dependencies and review the [development guide](deploy/dev/README.md) before running it on another machine.

From the repository root:

```bash
python3 deploy/dev/dev.py up
python3 deploy/dev/dev.py status
python3 deploy/dev/dev.py check
```

On first setup, the tool requests Keycloak administrator credentials, provisions the development realm and databases, generates secrets, and builds and starts the application containers. Local overrides belong in `.local-dev/settings.json`; generated credentials and runtime files stay in the Git-ignored `.local-dev/` directory.

| Resource | Default address or location |
| --- | --- |
| Web application | <http://localhost:4200> |
| Mailpit inbox | <http://localhost:8026> |
| Development accounts | `.local-dev/test-users.json` |

After source changes, rerun `up` to rebuild affected services. Use `python3 deploy/dev/dev.py logs auth-service` to inspect a service and `python3 deploy/dev/dev.py stop` to stop the application while retaining data.

### Frontend development server

With the backend environment available:

```bash
cd apps/web/nongthinh
npm ci
npm start
```

The Angular development server uses port `4200` and proxies `/api` to `http://localhost:8888` through [`proxy.conf.json`](apps/web/nongthinh/proxy.conf.json). Stop the containerized frontend first if it already occupies port `4200`. Authentication requires the frontend origin and OAuth callback to match the backend and Keycloak configuration.

### Build and test

Frontend, from `apps/web/nongthinh`:

```bash
npm run build
npm test -- --watch=false
```

Backend example, starting from the repository root:

```bash
cd services/agri-catalog-service
bash mvnw test
bash mvnw package
```

Each backend has its own Maven project; repeat the commands in the services you change. Integration tests may require additional infrastructure or configuration.

Deployment tooling tests, from the repository root:

```bash
python3 -B -m unittest discover -s deploy/dev -p 'test_*.py'
python3 -B -m unittest discover -s ci -p 'test_*.py'
```

Docker image builds skip application tests by default. Run the appropriate tests separately or enable `RUN_TESTS` in the backend deployment pipeline.

## Deployment and data setup

- [Local development](deploy/dev/README.md): prerequisites, configuration, and lifecycle commands.
- [Isolated CV deployment](deploy/dev/CV.md): the `cv` profile, backups, Keycloak setup, and TLS maintenance/activation flow.
- [Backend deployment](deploy/batch/README.md): Jenkins batch builds, secrets, release selection, and startup checks.
- [Frontend deployment](deploy/frontend/README.md): Nginx image, Jenkins pipeline, reverse proxy, and TLS setup.
- [Admin observability](docs/operations/admin-observability.md): optional Prometheus/Tempo integration and configuration.

Rice diagnosis needs an ONNX artifact and its class mapping to be registered and activated through the admin flow. Starting the containers does not seed or activate a model. Demo content is documented under [`docs/demo-seed/`](docs/demo-seed/); catalog samples are separate from live product data.

## Contributing

Keep changes within the relevant frontend or service directory, run the applicable checks, and follow the repository's [commit message convention](docs/commit-message-convention). Keep secrets and local runtime files out of commits. See the [endpoint development guide](docs/endpoint/agri-catalog-service/endpoint-development-guide.md) when adding APIs.
