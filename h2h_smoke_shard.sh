#!/bin/bash
set -e
POOLNAME=$1
MODE=play MANIFEST=match_manifest_h2h.json OPENINGS=0,1 POOL=$POOLNAME OUT_DIR=out-smoke-$POOLNAME POOL_SIZE=4 python3 -u run_h2h.py
