from __future__ import annotations

import os
import subprocess
from pathlib import Path


def _run_installer(
    *args: str,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    repo_root = Path(__file__).resolve().parents[1]
    return subprocess.run(
        [str(repo_root / "install.sh"), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_install_check_idempotent_and_uninstall_from_any_cwd(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    expected_src = (repo_root / "skill").resolve()
    target_dir = tmp_path / "skills_dir"
    other_cwd = tmp_path / "elsewhere"
    other_cwd.mkdir()

    # Check fails before install.
    pre_check = _run_installer("--check", "--no-cli", "--target", str(target_dir), cwd=other_cwd)
    assert pre_check.returncode != 0

    # Fresh install creates symlink to repo_root/skill.
    res = _run_installer("--no-cli", "--target", str(target_dir), cwd=other_cwd)
    assert res.returncode == 0, res.stderr
    link = target_dir / "lexis"
    assert link.is_symlink()
    assert link.resolve() == expected_src

    # Re-running install is idempotent.
    res_again = _run_installer("--no-cli", "--target", str(target_dir), cwd=other_cwd)
    assert res_again.returncode == 0, res_again.stderr
    assert "already installed" in res_again.stdout

    # --check succeeds.
    post_check = _run_installer("--check", "--no-cli", "--target", str(target_dir), cwd=other_cwd)
    assert post_check.returncode == 0, post_check.stderr

    # --uninstall removes the managed symlink.
    unres = _run_installer("--uninstall", "--no-cli", "--target", str(target_dir), cwd=other_cwd)
    assert unres.returncode == 0, unres.stderr
    assert not link.exists()
    assert not link.is_symlink()

    # --check fails after uninstall.
    after_un = _run_installer("--check", "--no-cli", "--target", str(target_dir), cwd=other_cwd)
    assert after_un.returncode != 0


def test_install_refuses_real_directory_and_guards_foreign_symlinks(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    expected_src = (repo_root / "skill").resolve()
    target_dir = tmp_path / "skills_dir"
    target_dir.mkdir()

    # Real directory must never be overwritten or removed, even with --force.
    real_dir = target_dir / "lexis"
    real_dir.mkdir()
    (real_dir / "keep.txt").write_text("do not delete\n", encoding="utf-8")

    for flags in (("--no-cli",), ("--force", "--no-cli"), ("--uninstall", "--force", "--no-cli")):
        res = _run_installer(*flags, "--target", str(target_dir), cwd=tmp_path)
        assert res.returncode != 0
        assert real_dir.is_dir()
        assert (real_dir / "keep.txt").is_file()

    # Foreign symlink requires --force to replace or remove.
    other_skill = tmp_path / "other_skill"
    other_skill.mkdir()
    foreign_target = tmp_path / "foreign_skills"
    foreign_target.mkdir()
    foreign_link = foreign_target / "lexis"
    foreign_link.symlink_to(other_skill)

    res_no_force = _run_installer("--no-cli", "--target", str(foreign_target), cwd=tmp_path)
    assert res_no_force.returncode != 0
    assert foreign_link.resolve() == other_skill.resolve()

    un_no_force = _run_installer("--uninstall", "--no-cli", "--target", str(foreign_target), cwd=tmp_path)
    assert un_no_force.returncode != 0
    assert foreign_link.is_symlink()

    res_force = _run_installer("--force", "--no-cli", "--target", str(foreign_target), cwd=tmp_path)
    assert res_force.returncode == 0, res_force.stderr
    assert foreign_link.resolve() == expected_src


def test_install_supports_multiple_targets(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    expected_src = (repo_root / "skill").resolve()
    t1 = tmp_path / "t1"
    t2 = tmp_path / "t2"

    res = _run_installer("--no-cli", "--target", str(t1), "--target", str(t2), cwd=tmp_path)
    assert res.returncode == 0, res.stderr
    assert (t1 / "lexis").resolve() == expected_src
    assert (t2 / "lexis").resolve() == expected_src

    chk = _run_installer("--check", "--no-cli", "--target", str(t1), "--target", str(t2), cwd=tmp_path)
    assert chk.returncode == 0, chk.stderr

    un = _run_installer("--uninstall", "--no-cli", "--target", str(t1), "--target", str(t2), cwd=tmp_path)
    assert un.returncode == 0, un.stderr
    assert not (t1 / "lexis").is_symlink()
    assert not (t2 / "lexis").is_symlink()


def test_install_auto_detects_claude_binary_and_respects_no_detect(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    expected_src = (repo_root / "skill").resolve()
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    claude_stub = fake_bin / "claude"
    claude_stub.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    claude_stub.chmod(0o755)

    env = {
        **os.environ,
        "HOME": str(fake_home),
        "PATH": f"{fake_bin}:/usr/bin:/bin",
    }

    res = _run_installer("--no-cli", cwd=tmp_path, env=env)
    assert res.returncode == 0, res.stderr
    assert (fake_home / ".agents" / "skills" / "lexis").resolve() == expected_src
    assert (fake_home / ".claude" / "skills" / "lexis").resolve() == expected_src

    chk = _run_installer("--check", "--no-cli", cwd=tmp_path, env=env)
    assert chk.returncode == 0, chk.stderr

    # --no-detect targets ~/.agents/skills only.
    fake_home2 = tmp_path / "home2"
    fake_home2.mkdir()
    env2 = {**env, "HOME": str(fake_home2)}
    res2 = _run_installer("--no-cli", "--no-detect", cwd=tmp_path, env=env2)
    assert res2.returncode == 0, res2.stderr
    assert (fake_home2 / ".agents" / "skills" / "lexis").resolve() == expected_src
    assert not (fake_home2 / ".claude" / "skills" / "lexis").exists()

    # Uninstall cleans up managed harness links even after binary is removed from PATH.
    claude_stub.unlink()
    un = _run_installer("--uninstall", "--no-cli", cwd=tmp_path, env=env)
    assert un.returncode == 0, un.stderr
    assert not (fake_home / ".claude" / "skills" / "lexis").is_symlink()
    assert not (fake_home / ".agents" / "skills" / "lexis").is_symlink()
