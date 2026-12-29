#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
SKILL_SRC="${REPO_DIR}/skill"
SKILL_MD="${SKILL_SRC}/SKILL.md"

usage() {
  cat <<'EOF'
Usage: install.sh [OPTIONS]

Install, verify, or uninstall the skill symlink and accompanying CLI tool.

Options:
  --check           Verify installation without making changes
  --uninstall       Remove managed symlink(s) and CLI tool
  --force           Replace existing symlink pointing elsewhere (never overwrites real directories)
  --target <dir>    Override target skills directory (repeatable; default: ~/.agents/skills + detected harnesses)
  --all             Target all standard harness directories (~/.agents, ~/.claude, ~/.codex, ~/.config/omp)
  --no-detect       Do not auto-detect claude/codex/omp binaries; target ~/.agents/skills only
  --no-cli          Manage only the skill symlink(s); skip uv tool CLI install/check/uninstall
  -h, --help        Show this help message
EOF
}

extract_skill_name() {
  local file="$1"
  awk '
    BEGIN { in_fm = 0 }
    NR == 1 && $0 == "---" { in_fm = 1; next }
    in_fm && $0 == "---" { exit }
    in_fm && $1 == "name:" {
      sub(/^name:[[:space:]]*/, "")
      gsub(/^["'\''"]|["'\''"]$/, "")
      print
      exit
    }
  ' "$file"
}

resolve_symlink_dest() {
  local link_path="$1"
  local raw_target
  raw_target="$(readlink "$link_path")"
  if [[ "$raw_target" != /* ]]; then
    raw_target="$(dirname -- "$link_path")/${raw_target}"
  fi
  if [[ -d "$raw_target" ]]; then
    (cd -- "$raw_target" && pwd -P)
  else
    printf '%s\n' "$raw_target"
  fi
}

if [[ ! -f "$SKILL_MD" ]]; then
  echo "error: missing skill router at ${SKILL_MD}" >&2
  exit 1
fi

SKILL_NAME="$(extract_skill_name "$SKILL_MD")"
if [[ -z "$SKILL_NAME" || ! "$SKILL_NAME" =~ ^[a-z0-9][a-z0-9_-]*$ ]]; then
  echo "error: could not parse valid 'name:' from ${SKILL_MD}" >&2
  exit 1
fi

HAS_CLI=0
if [[ -f "${REPO_DIR}/pyproject.toml" ]]; then
  HAS_CLI=1
fi

MODE="install"
FORCE=0
NO_CLI=0
NO_DETECT=0
USE_ALL=0
TARGETS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check)
      MODE="check"
      shift
      ;;
    --uninstall)
      MODE="uninstall"
      shift
      ;;
    --force)
      FORCE=1
      shift
      ;;
    --target)
      if [[ $# -lt 2 || -z "$2" ]]; then
        echo "error: --target requires a directory argument" >&2
        exit 2
      fi
      TARGETS+=("$2")
      shift 2
      ;;
    --all)
      USE_ALL=1
      shift
      ;;
    --no-detect)
      NO_DETECT=1
      shift
      ;;
    --no-cli)
      NO_CLI=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "error: unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ "$USE_ALL" -eq 1 && ${#TARGETS[@]} -gt 0 ]]; then
  echo "error: --all and --target cannot be combined" >&2
  exit 2
fi

if [[ "$USE_ALL" -eq 1 ]]; then
  TARGETS=(
    "${HOME}/.agents/skills"
    "${HOME}/.claude/skills"
    "${HOME}/.codex/skills"
    "${HOME}/.config/omp/skills"
  )
elif [[ ${#TARGETS[@]} -eq 0 ]]; then
  TARGETS=("${HOME}/.agents/skills")
  if [[ "$NO_DETECT" -ne 1 ]]; then
    if [[ "$MODE" == "uninstall" ]]; then
      for std_dir in "${HOME}/.claude/skills" "${HOME}/.codex/skills" "${HOME}/.config/omp/skills"; do
        if [[ -L "${std_dir}/${SKILL_NAME}" ]]; then
          TARGETS+=("$std_dir")
        fi
      done
    else
      command -v claude >/dev/null 2>&1 && TARGETS+=("${HOME}/.claude/skills")
      command -v codex >/dev/null 2>&1 && TARGETS+=("${HOME}/.codex/skills")
      command -v omp >/dev/null 2>&1 && TARGETS+=("${HOME}/.config/omp/skills")
    fi
  fi
fi

install_one_target() {
  local target_dir="$1"
  local abs_dir dest current
  mkdir -p "$target_dir" || return 1
  abs_dir="$(cd -- "$target_dir" && pwd -P)" || return 1
  dest="${abs_dir}/${SKILL_NAME}"

  if [[ -L "$dest" ]]; then
    current="$(resolve_symlink_dest "$dest")" || return 1
    if [[ "$current" == "$SKILL_SRC" ]]; then
      echo "ok: ${dest} -> ${SKILL_SRC} (already installed)"
      return 0
    fi
    if [[ "$FORCE" -ne 1 ]]; then
      echo "error: ${dest} is a symlink to ${current} (pass --force to replace)" >&2
      return 1
    fi
    ln -sfn "$SKILL_SRC" "$dest" || return 1
    echo "updated: ${dest} -> ${SKILL_SRC}"
    return 0
  fi

  if [[ -e "$dest" ]]; then
    echo "error: ${dest} exists and is not a symlink; refusing to overwrite" >&2
    return 1
  fi

  ln -s "$SKILL_SRC" "$dest" || return 1
  echo "installed: ${dest} -> ${SKILL_SRC}"
}

check_one_target() {
  local target_dir="$1"
  local abs_dir dest current
  if [[ ! -d "$target_dir" ]]; then
    echo "missing: target directory ${target_dir} does not exist" >&2
    return 1
  fi
  abs_dir="$(cd -- "$target_dir" && pwd -P)"
  dest="${abs_dir}/${SKILL_NAME}"

  if [[ ! -L "$dest" ]]; then
    if [[ -e "$dest" ]]; then
      echo "invalid: ${dest} exists but is not a symlink" >&2
    else
      echo "missing: ${dest} is not installed" >&2
    fi
    return 1
  fi

  current="$(resolve_symlink_dest "$dest")"
  if [[ "$current" != "$SKILL_SRC" ]]; then
    echo "mismatch: ${dest} -> ${current} (expected ${SKILL_SRC})" >&2
    return 1
  fi

  if [[ ! -f "${dest}/SKILL.md" ]]; then
    echo "broken: ${dest}/SKILL.md not readable" >&2
    return 1
  fi

  echo "ok: ${dest} -> ${SKILL_SRC}"
}

uninstall_one_target() {
  local target_dir="$1"
  local abs_dir dest current
  if [[ ! -d "$target_dir" ]]; then
    echo "ok: ${target_dir}/${SKILL_NAME} not present"
    return 0
  fi
  abs_dir="$(cd -- "$target_dir" && pwd -P)" || return 1
  dest="${abs_dir}/${SKILL_NAME}"

  if [[ -L "$dest" ]]; then
    current="$(resolve_symlink_dest "$dest")" || return 1
    if [[ "$current" != "$SKILL_SRC" && "$FORCE" -ne 1 ]]; then
      echo "error: ${dest} points to ${current}, not ${SKILL_SRC} (pass --force to remove)" >&2
      return 1
    fi
    rm "$dest" || return 1
    echo "removed: ${dest}"
    return 0
  fi

  if [[ -e "$dest" ]]; then
    echo "error: ${dest} exists and is not a symlink; refusing to remove" >&2
    return 1
  fi

  echo "ok: ${dest} not present"
}

manage_cli() {
  if [[ "$HAS_CLI" -ne 1 || "$NO_CLI" -eq 1 ]]; then
    return 0
  fi

  case "$MODE" in
    install)
      if ! command -v uv >/dev/null 2>&1; then
        echo "error: 'uv' not found on PATH (required to install ${SKILL_NAME} CLI, or pass --no-cli)" >&2
        return 1
      fi
      if [[ "$FORCE" -eq 1 ]]; then
        uv tool install --force --editable "$REPO_DIR" || return 1
      else
        uv tool install --editable "$REPO_DIR" || return 1
      fi
      echo "ok: installed ${SKILL_NAME} CLI (editable)"
      ;;
    check)
      if ! command -v "$SKILL_NAME" >/dev/null 2>&1; then
        echo "missing: '${SKILL_NAME}' CLI not found on PATH" >&2
        return 1
      fi
      echo "ok: CLI ${SKILL_NAME} -> $(command -v "$SKILL_NAME")"
      ;;
    uninstall)
      if ! command -v uv >/dev/null 2>&1; then
        echo "warning: 'uv' not found on PATH; skipping CLI uninstall" >&2
        return 0
      fi
      if uv tool list 2>/dev/null | grep -q "^${SKILL_NAME} "; then
        uv tool uninstall "$SKILL_NAME" || return 1
        echo "removed: ${SKILL_NAME} CLI"
      else
        echo "ok: ${SKILL_NAME} CLI not installed"
      fi
      ;;
  esac
}

STATUS=0
for t in "${TARGETS[@]}"; do
  case "$MODE" in
    install)   install_one_target "$t" || STATUS=1 ;;
    check)     check_one_target "$t" || STATUS=1 ;;
    uninstall) uninstall_one_target "$t" || STATUS=1 ;;
  esac
done

manage_cli || STATUS=1

exit "$STATUS"
