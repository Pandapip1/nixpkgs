#!/usr/bin/env bash
# QD_MEM_MB=4096
# QD_THREADS=1-4
# QD_EST_MIN=5
# QD_LIMIT_SEC=300
# QD_PAUSE=rerun
# QD_BUILD=1
set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
stage=${1:?missing fixed stage identity}
test $# -eq 1
exec python3 "$script_dir/client-stage.py" "$stage"
