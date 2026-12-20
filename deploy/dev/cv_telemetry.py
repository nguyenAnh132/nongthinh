"""Opt-in private telemetry for the original nongthinh-cv Compose project."""
from __future__ import annotations

import copy
import os
import re
import stat
from pathlib import Path

_MARKER = "observability-enabled"
_PAYLOAD = b"enabled\n"
_FILES = ("prometheus.yml", "tempo.yml", "collector.yml", "opentelemetry-javaagent.jar")
_SCRAPE = "nt-observe-scrape"
_INGEST = "nt-observe-ingest"
_BACKEND = "nt-observe-backend"
_PROM_VOLUME = "nt-observe-prometheus-data"
_TEMPO_VOLUME = "nt-observe-tempo-data"
_SUBNET = "10.253.88.0/28"
_SCRAPE_IPS = {
    "agri-catalog-service": "10.253.88.3",
    "file-service": "10.253.88.4",
    "post-service": "10.253.88.5",
    "rice-disease-diagnosis-service": "10.253.88.6",
}
_AGENT = "/opt/nongthinh-observability/opentelemetry-javaagent.jar"
_SENDER_NAMES = ("api-gateway", "post-service")


def _opted_in(path: Path) -> bool:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise ValueError("cannot open Nông Thịnh observability opt-in safely") from exc
    with os.fdopen(fd, "rb") as marker:
        info = os.fstat(marker.fileno())
        if (not stat.S_ISREG(info.st_mode)
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_uid != os.geteuid()
                or info.st_size != len(_PAYLOAD)
                or marker.read(len(_PAYLOAD) + 1) != _PAYLOAD):
            raise ValueError("invalid Nông Thịnh observability opt-in; expected owned regular 0600 file with enabled newline")
    return True


def _assets(state_dir: Path) -> Path:
    data = state_dir / "telemetry"
    if not data.is_absolute() or data.is_symlink() or not data.is_dir():
        raise ValueError("Nông Thịnh observability requires an absolute, regular state telemetry directory")
    for filename in _FILES:
        info = (data / filename).lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022 or not info.st_size):
            raise ValueError(f"unsafe Nông Thịnh observability asset: {filename}")
    return data


def _bind(file: Path, target: str) -> dict:
    return {
        "type": "bind", "source": str(file), "target": target,
        "read_only": True, "bind": {"create_host_path": False},
    }


def _volume(name: str, target: str) -> dict:
    return {"type": "volume", "source": name, "target": target}


def _base(image: str, labels: dict, memory: str, cpus: float) -> dict:
    return {
        "image": image, "labels": dict(labels), "mem_limit": memory, "cpus": cpus,
        "restart": "unless-stopped", "read_only": True,
        "security_opt": ["no-new-privileges:true"], "cap_drop": ["ALL"],
        "tmpfs": ["/tmp:size=16m,noexec,nosuid,nodev"],
        "logging": {"driver": "local", "options": {"max-size": "5m", "max-file": "2"}},
    }


def _services(data: Path, labels: dict) -> dict:
    return {
        "nt-prometheus": {
            **_base("prom/prometheus:v3.5.3", labels, "256m", 0.5),
            "command": [
                "--config.file=/etc/prometheus/prometheus.yml",
                "--storage.tsdb.path=/prometheus",
                "--storage.tsdb.retention.time=8h",
                "--storage.tsdb.retention.size=192MB",
                "--query.timeout=8s", "--query.max-concurrency=3",
                "--query.max-samples=500000",
            ],
            "networks": {_SCRAPE: {"ipv4_address": "10.253.88.2"}, _BACKEND: None},
            "volumes": [
                _bind(data / "prometheus.yml", "/etc/prometheus/prometheus.yml"),
                _volume(_PROM_VOLUME, "/prometheus"),
            ],
        },
        "nt-tempo": {
            **_base("grafana/tempo:2.9.0", labels, "512m", 0.75),
            "command": ["-target=all", "-config.file=/etc/tempo/tempo.yml"],
            "networks": {_BACKEND: None},
            "volumes": [
                _bind(data / "tempo.yml", "/etc/tempo/tempo.yml"),
                _volume(_TEMPO_VOLUME, "/var/tempo"),
            ],
        },
        "nt-otel-collector": {
            **_base("otel/opentelemetry-collector-contrib:0.138.0", labels, "192m", 0.5),
            "command": ["--config=/etc/otelcol-contrib/config.yaml"],
            "networks": {_INGEST: None, _BACKEND: None},
            "volumes": [_bind(data / "collector.yml", "/etc/otelcol-contrib/config.yaml")],
        },
    }


def _attach(service: dict, network: str, ipv4: str | None = None) -> None:
    if "network_mode" in service:
        raise ValueError("CV telemetry refuses explicit service network_mode")
    nets = service.get("networks", {"default": None})
    if isinstance(nets, list):
        nets = dict.fromkeys(nets)
    if not isinstance(nets, dict) or not nets or network in nets:
        raise ValueError("invalid or conflicting CV service networks")
    service["networks"] = {**nets, network: {"ipv4_address": ipv4} if ipv4 else None}


def _env(service: dict) -> dict:
    env = service.setdefault("environment", {})
    if not isinstance(env, dict):
        raise ValueError("CV service environment must be a mapping")
    return env


def _add_agent(service: dict, data: Path, service_name: str) -> None:
    _attach(service, _INGEST)
    env = _env(service)
    java = env.get("JAVA_TOOL_OPTIONS", "")
    if not isinstance(java, str) or re.search(r"(?:^|[\s'\"=])-javaagent:", java):
        raise ValueError(f"conflicting JAVA_TOOL_OPTIONS for {service_name}")
    env.update({
        "JAVA_TOOL_OPTIONS": f"{java} -javaagent:{_AGENT}".strip(),
        "OTEL_SERVICE_NAME": service_name,
        "OTEL_RESOURCE_ATTRIBUTES": (
            "service.namespace=nongthinh-cv,deployment.environment.name=nongthinh-cv"
        ),
        "OTEL_TRACES_EXPORTER": "otlp",
        "OTEL_METRICS_EXPORTER": "none",
        "OTEL_LOGS_EXPORTER": "none",
        "OTEL_PROPAGATORS": "tracecontext",
        "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
        "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": "http/protobuf",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://nt-otel-collector:4318/v1/traces",
        "OTEL_EXPORTER_OTLP_TRACES_TIMEOUT": "3000",
        "OTEL_TRACES_SAMPLER": "traceidratio",
        "OTEL_TRACES_SAMPLER_ARG": "0.10",
        "OTEL_BSP_MAX_QUEUE_SIZE": "256",
        "OTEL_BSP_MAX_EXPORT_BATCH_SIZE": "32",
        "OTEL_BSP_SCHEDULE_DELAY": "2000",
        "OTEL_BSP_EXPORT_TIMEOUT": "3000",
    })
    mounts = service.setdefault("volumes", [])
    if not isinstance(mounts, list) or any(_AGENT in str(mount) for mount in mounts):
        raise ValueError(f"conflicting javaagent mount for {service_name}")
    mounts.append(_bind(data / "opentelemetry-javaagent.jar", _AGENT))


def _extend(items: dict, additions: dict) -> None:
    overlap = items.keys() & additions.keys()
    if overlap:
        raise ValueError(f"conflicting CV telemetry objects: {', '.join(sorted(overlap))}")
    items.update(additions)


def enable(result: dict, state_dir: str | os.PathLike) -> dict:
    """Return original object when disabled; return modified copy when enabled.

    Intent marker/asset errors fail closed. No writes, external calls, Compose
    changes, or mutation of result. The caller owns image/hash, subnet and disk
    preflight plus first activation; only use on original nongthinh-cv.
    """
    directory = Path(state_dir)
    if not _opted_in(directory / _MARKER):
        return result
    if result.get("name") != "nongthinh-cv":
        raise ValueError("observability module only accepts the nongthinh-cv Compose project")
    data = _assets(directory)
    candidate = copy.deepcopy(result)
    services = candidate["services"]
    labels = services["bo-portal-service"].get("labels", {})
    owner = labels.get("nongthinh.owner") if isinstance(labels, dict) else None
    required = set(_SCRAPE_IPS) | set(_SENDER_NAMES) | {"bo-portal-service"}
    if not owner or any(
        not isinstance(services.get(name, {}).get("labels"), dict)
        or services[name]["labels"].get("nongthinh.owner") != owner
        for name in required
    ):
        raise ValueError("missing CV service or inconsistent Nông Thịnh ownership")
    own = {"nongthinh.owner": owner}
    _extend(services, _services(data, own))
    _extend(candidate.setdefault("networks", {}), {
        _SCRAPE: {"internal": True, "labels": dict(own),
                  "ipam": {"config": [{"subnet": _SUBNET}]}},
        _INGEST: {"internal": True, "labels": dict(own)},
        _BACKEND: {"internal": True, "labels": dict(own)},
    })
    _extend(candidate.setdefault("volumes", {}), {
        _PROM_VOLUME: {"labels": dict(own)},
        _TEMPO_VOLUME: {"labels": dict(own)},
    })
    for name, address in _SCRAPE_IPS.items():
        _attach(services[name], _SCRAPE, address)
        _env(services[name]).update({
            "NONGTHINH_OBSERVABILITY_PRIVATE_SCRAPE_ENABLED": "true",
            "MANAGEMENT_SERVER_ADDRESS": address, "MANAGEMENT_SERVER_PORT": "9465",
            "MANAGEMENT_ENDPOINTS_WEB_BASE_PATH": "/actuator",
            "MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE": "health,prometheus",
        })
    for name in _SENDER_NAMES:
        _add_agent(services[name], data, name)
    _attach(services["bo-portal-service"], _BACKEND)
    _env(services["bo-portal-service"]).update({
        "NONGTHINH_OBSERVABILITY_ENABLED": "true",
        "NONGTHINH_OBSERVABILITY_PROMETHEUS_URL": "http://nt-prometheus:9090",
        "NONGTHINH_OBSERVABILITY_TEMPO_URL": "http://nt-tempo:3200",
    })
    return candidate
