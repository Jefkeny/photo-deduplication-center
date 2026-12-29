"""Non-root, no daemon. Example: python3 -I tests/compose_test.py /path/to/compose-v2."""

import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

source = Path(__file__).resolve().parents[1]
host = runpy.run_path(str(source / "scripts/host.py"))
H = host["install"].__globals__
cli = sys.argv[1:] or ["docker", "compose"]


def call(*args):
    return subprocess.check_output(
        cli + list(args),
        env={"PATH": os.getenv("PATH", ""), "HOME": os.environ.get("HOME", "/tmp")},
    )


print("Python", sys.version.split()[0], call("version", "--short").decode().strip())
template = H["parse"]((source / ".env.example").read_text())
assert H["compose"](template) == (source / "docker-compose.yaml").read_bytes()


def probe(count, pids, readonly=True):
    with tempfile.TemporaryDirectory() as d:
        parent = Path(d)
        root = parent / "project"
        main = parent / "main photos"
        target = main / "target"
        q = parent / "quarantine"
        root.mkdir()
        target.mkdir(parents=True)
        q.mkdir()
        H.update(
            ROOT=root,
            ENV=root / ".env",
            PROJECT=root / "docker-compose.yaml",
            LAYOUT=root / "config/layout.json",
            REQUEST=root / "config/switch/request.json",
        )
        config = dict(
            template,
            MAIN=str(main),
            PUID=str(os.getuid()),
            PGID=str(os.getgid()),
            PID_LIMIT="96",
            QUARANTINE=str(q) if count or not readonly else "",
            TARGET=str(target) if count else "",
        )
        for i in range(1, count + 1):
            s = parent / ("secondary " + str(i))
            s.mkdir()
            config["SECONDARY_" + str(i)] = str(s)
        desired = "true" if pids else "false"
        probe_docker = patch.dict(
            H, docker=lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=desired)
        )
        with probe_docker, contextlib.redirect_stdout(io.StringIO()):
            H["install"](config, offline=False)
        actual = H["parse"](H["ENV"].read_text())
        cfg = H["verify"](actual)
        assert cfg["roots"]["main"]["path"] == str(main)
        assert H["compose_from_layout"](cfg) == H["PROJECT"].read_bytes()
        assert actual["MAIN_RO"] == "true"
        if not readonly:
            actual["MAIN_RO"] = "false"
            H["put"](H["ENV"], H["encode"](actual))
        project = json.loads(
            call("--env-file", str(H["ENV"]), "-f", str(H["PROJECT"]), "config", "--format", "json")
        )
        services = project["services"]
        assert set(services) == {"web", "writer", "scanner", "notify"}
        for name, service in services.items():
            assert service["image"] == H["IMAGE"]
            assert service["pull_policy"] == "missing" and "build" not in service
            mounts = {v["target"]: v for v in service["volumes"]}
            assert "pids_limit" in service if pids else "pids_limit" not in service
            assert "cpus" not in service and "privileged" not in service and service["read_only"]
            assert service.get("command") == [name] and service["restart"] == "unless-stopped"
            assert service["healthcheck"]["test"][-1] == name
            assert bool(service.get("ports")) == (name == "web")
            assert service["network_mode"] == ("bridge" if name in ("notify", "web") else "none")
            if name == "notify":
                assert set(mounts) == {"/outbox", "/config/telegram", "/run/secrets/pdc_telegram"}
                continue
            assert mounts["/libraries/main"].get("read_only", False) == (
                readonly or name != "writer"
            )
            assert mounts["/libraries/main"]["source"] == str(main)
            assert ("/delivery" in mounts) == (name == "writer" and count > 0)
            for i in range(1, count + 1):
                assert mounts["/libraries/s" + str(i)].get("read_only", False) == (name != "writer")
            assert all(v["source"] != "/var/run/docker.sock" for v in mounts.values())
        print("PASS", count, "Secondary · PID", pids, "· Main RO", readonly)


for args in ((0, False), (1, False), (2, True), (2, False, False)):
    probe(*args)
