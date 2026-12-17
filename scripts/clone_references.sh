#!/usr/bin/env bash
set -euo pipefail

# Shallow-clone curated reference and build repositories for CFO-Memory.
# Clones into ./references (tracked as Git submodules in .gitmodules) so agents
# can inspect APIs and patterns without polluting the product codebase.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REF_DIR="${ROOT_DIR}/references"

mkdir -p \
  "${REF_DIR}/p0-core" \
  "${REF_DIR}/p1-optional" \
  "${REF_DIR}/study-patterns" \
  "${REF_DIR}/dev-skills"

clone_repo() {
  local group="$1"
  local url="$2"
  local name
  name="$(basename "${url}" .git)"
  local dest="${REF_DIR}/${group}/${name}"
  if [ -d "${dest}" ]; then
    echo "skip (exists): ${group}/${name}"
  else
    echo "cloning ${url} -> references/${group}/${name}"
    git clone --depth 1 "${url}" "${dest}"
  fi
}

# --- P0: Direct build dependencies / mandatory core ---
clone_repo "p0-core" "https://github.com/vectorize-io/hindsight"
clone_repo "p0-core" "https://github.com/langchain-ai/langgraph"
clone_repo "p0-core" "https://github.com/docling-project/docling"
clone_repo "p0-core" "https://github.com/pola-rs/polars"
clone_repo "p0-core" "https://github.com/langfuse/langfuse"

# --- P1: Optional / later-stage ---
clone_repo "p1-optional" "https://github.com/pydantic/pydantic-ai"
clone_repo "p1-optional" "https://github.com/duckdb/duckdb"
clone_repo "p1-optional" "https://github.com/Nixtla/statsforecast"
clone_repo "p1-optional" "https://github.com/PaddlePaddle/PaddleOCR"
clone_repo "p1-optional" "https://github.com/BerriAI/litellm"
clone_repo "p1-optional" "https://github.com/ComposioHQ/composio"
clone_repo "p1-optional" "https://github.com/razorpay/razorpay-mcp-server"
clone_repo "p1-optional" "https://github.com/github/github-mcp-server"

# --- Study patterns ONLY (DO NOT install or copy GPL/BSL/overlapping code) ---
clone_repo "study-patterns" "https://github.com/agno-agi/agno"
clone_repo "study-patterns" "https://github.com/openclaw/openclaw"
clone_repo "study-patterns" "https://github.com/NousResearch/hermes-agent"
clone_repo "study-patterns" "https://github.com/supermemoryai/supermemory"
clone_repo "study-patterns" "https://github.com/mem0ai/mem0"
clone_repo "study-patterns" "https://github.com/getzep/graphiti"
clone_repo "study-patterns" "https://github.com/topoteretes/cognee"
clone_repo "study-patterns" "https://github.com/letta-ai/letta"
clone_repo "study-patterns" "https://github.com/arrobalytics/django-ledger"
clone_repo "study-patterns" "https://github.com/frappe/erpnext"
clone_repo "study-patterns" "https://github.com/akaunting/akaunting"
clone_repo "study-patterns" "https://github.com/beancount/beancount"
clone_repo "study-patterns" "https://github.com/actualbudget/actual"
clone_repo "study-patterns" "https://github.com/Arize-ai/phoenix"
clone_repo "study-patterns" "https://github.com/modelcontextprotocol/servers"

# --- Coding-agent dev tools & skills ---
clone_repo "dev-skills" "https://github.com/obra/superpowers"
clone_repo "dev-skills" "https://github.com/DietrichGebert/ponytail"
clone_repo "dev-skills" "https://github.com/rtk-ai/rtk"
clone_repo "dev-skills" "https://github.com/upstash/context7"
clone_repo "dev-skills" "https://github.com/anthropics/skills"

echo "Done. All reference repos are under ${REF_DIR}."
