#!/usr/bin/env bash
# Safe launcher for the bounded, read-only identity observation harness.
set -euo pipefail
cd /home/harry/AceCode/chezaportsimulator
exec .venv/bin/python identity_simulator.py "$@"
