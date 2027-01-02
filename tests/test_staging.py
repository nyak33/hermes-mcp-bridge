import json
import os
import stat
from pathlib import Path

import pytest

from bridge.staging import initialize, read_private_json, StagingError


def test_initialized_staging_files_are_private_and_distinct(tmp_path, capsys):
    parent = tmp_path / "runtime"
    result = initialize(parent, port=8765)
    assert result == parent
    assert stat.S_IMODE(parent.stat().st_mode) == 0o700
    for path in parent.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    owner = read_private_json(parent/"owner.json")
    worker = read_private_json(parent/"worker.json")
    admin = read_private_json(parent/"admin.json")
    controller = read_private_json(parent/"controller.json")
    assert len({owner["token"], worker["token"], admin["token"]}) == 3
    assert controller["grants"][admin["token"]]["enrollment_delegate"] == owner["token"]
    assert "enrollment_delegate" not in controller["grants"][owner["token"]]
    assert owner["url"] == worker["url"] == "http://127.0.0.1:8765"
    assert controller["grants"][owner["token"]]["role"] == "owner"
    assert controller["grants"][worker["token"]]["role"] == "worker"
    assert controller["projects"] == [["staging-local","simulation"]]
    assert owner["token"] not in capsys.readouterr().out
    assert (parent/"postgres_password").read_text().strip() in controller["dsn"]


def test_no_overwrite_existing_runtime(tmp_path):
    directory = tmp_path/"runtime"
    initialize(directory, port=8765)
    old = (directory/"owner.json").read_bytes()
    with pytest.raises(StagingError):
        initialize(directory,port=8766)
    assert (directory/"owner.json").read_bytes() == old


@pytest.mark.parametrize("port",[0,80,65536])
def test_invalid_port_creates_nothing(tmp_path,port):
    target=tmp_path/"runtime"
    with pytest.raises(StagingError):
        initialize(target,port=port)
    assert not target.exists()


def test_private_reader_refuses_loose_permissions_or_symlink(tmp_path):
    path=tmp_path/"secret.json"
    path.write_text('{"token":"private"}')
    path.chmod(0o644)
    with pytest.raises(StagingError):
        read_private_json(path)
    path.chmod(0o600)
    link=tmp_path/"link"
    link.symlink_to(path)
    with pytest.raises(StagingError):
        read_private_json(link)
    assert read_private_json(path)=={"token":"private"}


def test_private_reader_does_not_expose_invalid_json(tmp_path):
    path=tmp_path/"bad.json"
    path.write_text("secret token not json")
    path.chmod(0o600)
    with pytest.raises(StagingError) as exc:
        read_private_json(path)
    assert "secret token" not in str(exc.value)
