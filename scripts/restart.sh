#!/bin/bash
d="$(dirname "$0")"; bash "$d/stop.sh"; sleep 3; bash "$d/start.sh"
