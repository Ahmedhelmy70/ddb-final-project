#!/bin/sh
docker compose start "${1:-roach2}" && echo "started ${1:-roach2}"
