#!/usr/bin/env bash
# Launch GeezSpeed. Pass --cli FOLDER [--size 5G] for the terminal version.
cd "$(dirname "$(readlink -f "$0")")" && exec python3 -m geezspeed "$@"
