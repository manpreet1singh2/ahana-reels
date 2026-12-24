#!/bin/bash
# The steps of the Photos workflow (.github/workflows/photos.yml), kept here so that a step that
# fails does fail: the first three Photos runs reported "0 sets to make" because the factory had
# not started at all (a system library was missing) and the workflow took silence for zero.
# Nothing here posts anything or writes the factory's state.
# Usage: photos_ci.sh setup | detector | have | plan [most] | comfy <stories> | make <stories> | after
set -euo pipefail
cd "$(dirname "$0")/.."
REL=photo-stills

libs() {   # the drawing library needs two system libraries that are not on GitHub's image
  ready() { [ -e /usr/lib/x86_64-linux-gnu/libEGL.so.1 ] && [ -e /usr/lib/x86_64-linux-gnu/libGL.so.1 ]; }
  if ready; then echo "system libraries: already on the image"; return; fi
  if ls ~/debs/*.deb >/dev/null 2>&1; then   # the copy the posting workflow keeps in the cache: no network needed
    sudo timeout -k 10 300 dpkg -i ~/debs/*.deb >/dev/null 2>&1 || true
    if ready; then echo "system libraries: installed from the saved copy (no network)"; return; fi
    sudo timeout -k 10 120 dpkg --configure -a >/dev/null 2>&1 || true
  fi
  local limit APT
  for limit in 90 240 240; do
    APT="sudo timeout -k 10 $limit apt-get -o Acquire::Retries=3 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 -o DPkg::Lock::Timeout=90"
    $APT update -qq || echo "package lists: not read in time"
    if $APT install -y -qq libegl1 libgl1 >/dev/null && ready; then echo "system libraries: installed from Ubuntu's servers"; return; fi
    sudo timeout -k 10 120 dpkg --configure -a >/dev/null 2>&1 || true
    sleep 5
  done
  echo "::error::The system libraries could not be installed"; exit 1
}

setup() {
  libs
  local i ok=0
  for i in 1 2 3; do
    if timeout 300 pip install -q --retries 2 --timeout 20 -r requirements.txt; then ok=1; break; fi
    sleep 10
  done
  [ "$ok" = 1 ] || { echo "::error::The Python packages could not be installed"; exit 1; }
  mkdir -p data
  if [ -f state/factory.db ]; then cp state/factory.db data/factory.db; fi   # a copy: nothing is written back
  printf 'llm: {enabled: false}\nschedule: {engine: builtin}\n' > config/local.yaml
  # The factory must start. If it does not, this step fails here, with the reason in the log.
  ./factoryctl photo-keys > /dev/null
  echo "the factory starts"
}

detector() {   # the exposure detector every picture is read by (factory/safety.py); without it no photo is made
  pip install -q --no-deps nudenet==3.4.2
  python - <<'P'
import numpy as np
from factory import safety
print("exposure detector ready:", safety.exposed(np.zeros((64, 64, 3), np.uint8)) == [])
P
}

have() {   # the sets stored on the release: data/assets.tsv (name, time) and data/stills_have.txt (names)
  local i
  mkdir -p data
  for i in 1 2 3; do
    if gh release view "$REL" --json assets --jq '.assets[] | [.name, .createdAt] | @tsv' > data/assets.tsv 2>/dev/null; then
      cut -f1 data/assets.tsv > data/stills_have.txt
      return
    fi
    # No such release yet: it is made here, once.
    gh release create "$REL" --prerelease --title "Photo stills (working files)" \
      --notes "Working files of the Reels factory: the photoreal stills of the stories that are coming up, one zip file a story. Made by the Photos workflow, fetched by the posting run, removed a few days after use. Nothing here needs attention." >/dev/null 2>&1 || true
    sleep 4
  done
  echo "::error::The release $REL could not be read or made"; exit 1
}

plan() {   # which job makes which stories
  local most="${1:-14}" jobs n
  have
  jobs=$(./factoryctl photo-jobs --most "$most" | tail -1)
  n=$(python3 -c 'import json, sys; print(len(json.loads(sys.argv[1])))' "$jobs")
  { echo "jobs=$jobs"; echo "n=$n"; } >> "$GITHUB_OUTPUT"
  {
    echo "Sets stored: $(wc -l < data/stills_have.txt). Sets missing: $(./factoryctl photo-need | tail -1). Jobs in this run: $n."
    python3 -c 'import json, sys
for j in json.loads(sys.argv[1]):
    print("- job %s: %s" % (j["job"], j["titles"]))' "$jobs"
  } | tee -a "$GITHUB_STEP_SUMMARY"
}

SD15="checkpoints/v1-5-pruned-emaonly-fp16.safetensors|https://huggingface.co/Comfy-Org/stable-diffusion-v1-5-archive/resolve/main/v1-5-pruned-emaonly-fp16.safetensors|"

comfy() {   # ComfyUI with the models this job's stories are made with, started
  local stories="$1"
  have
  bash scripts/comfy_cloud.sh install
  # Stories with a woman in a picture are made with plain Stable Diffusion 1.5 (photo.with_women). It is fetched
  # only by the jobs that have such a story: 2 GB that the others do not need.
  if ./factoryctl photo-checkpoints --stories "$stories" | grep -qx "v1-5-pruned-emaonly-fp16.safetensors"; then
    COMFY_EXTRA_MODELS="$SD15" bash scripts/comfy_cloud.sh install
  fi
  bash scripts/download_models.sh face
  bash scripts/comfy_cloud.sh start
}

make() {   # one job: the sets of its own stories
  local stories="$1" made=0 blocked=0 ok=1 f z s old i
  have
  # Pictures that have not changed since an earlier set of the same story are kept.
  ./factoryctl photo-reuse --stories "$stories" | while read -r f; do
    [ -n "$f" ] || continue
    if timeout 90 gh release download "$REL" -p "$f" -D data/stills_in --clobber; then ./factoryctl photo-unpack "data/stills_in/$f" > /dev/null || true; fi
  done
  ./factoryctl photos --stories "$stories" > data/photos.json || { ok=0; echo "::error::The photo run stopped early"; bash scripts/comfy_cloud.sh log 60 || true; }
  cat data/photos.json || true
  # A finished set is stored as a zip file; for a set that could not be made (a picture that never
  # came out fit to keep) a note is stored instead, so that it is not tried again as it is.
  # Only pictures that passed the exposure check are ever in a zip file.
  for z in data/stills_out/*.zip data/stills_out/blocked-*.txt; do
    [ -f "$z" ] || continue
    for i in 1 2 3; do
      if gh release upload "$REL" "$z" --clobber; then
        case "$z" in *.zip) made=$((made + 1));; *) blocked=$((blocked + 1));; esac
        break
      fi
      sleep 10
    done
    # What the store held for an earlier version of the same story is not needed any more.
    s=$(basename "$z" | cut -d- -f2)
    { grep -E "^(stills|blocked)-$s-" data/stills_have.txt || true; } | { grep -vx "$(basename "$z")" || true; } | while read -r old; do
      gh release delete-asset "$REL" "$old" -y || true
    done
  done
  echo "Job for $stories: $made sets made and stored, $blocked could not be made." | tee -a "$GITHUB_STEP_SUMMARY"
  [ "$ok" = 1 ]
}

after() {  # once, after all the jobs: tidy the release, and go on if sets are still missing
  local keep name at age n new started
  have
  # A set is removed when its story is no longer among the coming ones and it is over two days old.
  keep=$(./factoryctl photo-keys | cut -f1)
  while IFS=$'\t' read -r name at; do
    [ -n "$name" ] || continue
    if grep -qxF "$name" <<< "$keep"; then continue; fi
    age=$(( $(date +%s) - $(date -d "$at" +%s) ))
    if [ "$age" -gt 172800 ]; then gh release delete-asset "$REL" "$name" -y && echo "removed $name"; fi
  done < data/assets.tsv
  n=$(./factoryctl photo-need | tail -1)
  started=$(gh run view "$GITHUB_RUN_ID" --json createdAt --jq .createdAt)
  new=$(awk -F'\t' -v t="$started" '$2 >= t { c++ } END { print c + 0 }' data/assets.tsv)   # both are UTC times in the same form
  echo "Sets still missing: $n. Sets this run stored: $new." | tee -a "$GITHUB_STEP_SUMMARY"
  # Only after a run that made something: a run that could make nothing must not start another.
  if [ "$n" -gt 0 ] && [ "$new" -gt 0 ]; then
    gh workflow run photos.yml --ref main && echo "Started the next Photos run." | tee -a "$GITHUB_STEP_SUMMARY"
  fi
}

case "${1:-}" in
  setup) setup;; detector) detector;; have) have;; plan) plan "${2:-14}";; comfy) comfy "${2:-}";; make) make "${2:-}";; after) after;;
  *) echo "Usage: photos_ci.sh setup | detector | have | plan [most] | comfy <stories> | make <stories> | after"; exit 1;;
esac
