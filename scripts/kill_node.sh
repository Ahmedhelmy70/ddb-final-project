#!/bin/sh
# usage: scripts/kill_node.sh roach2   -> hard-kills the container (simulates a crash)
docker compose kill "${1:-roach2}" && echo "killed ${1:-roach2}"
