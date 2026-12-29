# SPDX-License-Identifier: Apache-2.0
"""Assert the resolved isolation contract without echoing credentials."""

CLIENTS = {
    "auto-ontology": 33141,
    "ingestion-service": 33241,
    "auto-ontology-migrate": None,
    "frontend-migrate": None,
    "auto-ontology-frontend": 33041,
}
DEPENDENCIES = {
    "postgres": {},
    "auto-ontology": {
        "postgres": "service_started",
        "ingestion-service": "service_started",
        "auto-ontology-migrate": "service_completed_successfully",
    },
    "ingestion-service": {
        "postgres": "service_started",
        "auto-ontology-migrate": "service_completed_successfully",
    },
    "auto-ontology-migrate": {"postgres": "service_healthy"},
    "frontend-migrate": {"postgres": "service_healthy"},
    "auto-ontology-frontend": {
        "auto-ontology": "service_healthy",
        "frontend-migrate": "service_completed_successfully",
    },
}


def check_client(env):
    expected = {
        "POSTGRES_HOST": "postgres",
        "POSTGRES_PORT": "5432",
        "POSTGRES_DATABASE": "auto_ontology_defa41_test",
    }
    if any(str(env.get(k)) != v for k, v in expected.items()):
        raise ValueError("Refusing an unexpected database target")


def check_history(has_user_id, analytics_rows):
    if not has_user_id and analytics_rows != 0:
        raise ValueError("The old analytics table could lose historical rows")


def audit(config):
    assert config["name"] == "defa41-documents"
    services = config["services"]
    assert set(services) == set(DEPENDENCIES)
    assert (
        config["volumes"]["postgres_data"]["name"] == "defa41-documents_postgres_data"
    )
    assert (
        config["volumes"]["documents_data"]["name"] == "defa41-documents_documents_data"
    )
    report = {}
    for name, deps in DEPENDENCIES.items():
        service = services[name]
        assert {
            k: v["condition"] for k, v in service.get("depends_on", {}).items()
        } == deps
        assert not service.get("build") and not service.get("network_mode")
        assert set(service["networks"]) == {"default"}
        ports = service.get("ports", [])
        expected_port = 55441 if name == "postgres" else CLIENTS[name]
        if expected_port is None:
            assert not ports
        else:
            assert len(ports) == 1 and ports[0]["host_ip"] == "127.0.0.1"
            assert int(ports[0]["published"]) == expected_port
        if name in CLIENTS:
            check_client(service["environment"])
            assert service["image"] == f"defa41-e7:{name}-30f8831e"
            assert service["pull_policy"] == "never"
        assert ("host.docker.internal" in str(service.get("extra_hosts", []))) == (
            name == "auto-ontology"
        )
        volumes = [
            {
                k: v
                for k, v in item.items()
                if k in {"source", "type", "target", "read_only"}
            }
            for item in service.get("volumes", [])
        ]
        if name == "postgres":
            assert volumes == [
                {
                    "type": "volume",
                    "source": "postgres_data",
                    "target": "/var/lib/postgresql/data",
                }
            ]
        if name == "auto-ontology":
            assert any(
                x.get("read_only") and x["target"] == "/opt/document-models"
                for x in volumes
            )
            assert any(
                x.get("source") == "documents_data" and x["target"] == "/data/documents"
                for x in volumes
            )
        report[name] = dict(
            depends_on=deps,
            ports=ports,
            image=service["image"],
            volumes=[
                {k: v for k, v in x.items() if k != "source" or x["type"] == "volume"}
                for x in volumes
            ],
        )
    return report
