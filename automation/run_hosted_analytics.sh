#!/usr/bin/env bash
# Private entry point for the isolated analytics launcher.
# Run only on a fresh ephemeral hosted runner, never on a Day 1 runner.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
export VORTEX_STRICT=1
export GOOGLE_SHEET_ID="${GOOGLE_SHEET_ID:-1T4hmjeR3w_UXi3al_NgJneGpza6so6K6xtAt48YG7mM}"
export GOOGLE_DRIVE_FOLDER_ID="${GOOGLE_DRIVE_FOLDER_ID:-1Xu19DnKVz-Zhb2q90lQXl5MfIPKUH0pd}"
export GOOGLE_DRIVE_GRAPHICS_ID="${GOOGLE_DRIVE_GRAPHICS_ID:-1oo-NsVznE3FXFTc7COmzFnoUKTcCEnVw}"
# Never send the private model output, Drive identifiers, or detailed logs
# to the public host repository's Actions log or artifact storage.
umask 077
log_dir="$(mktemp -d "$RUNNER_TEMP/analytics-private-XXXXXX")"
trap 'rm -rf "$log_dir"' EXIT
stage() {
  local label="$1"
  shift
  printf 'Analytics: %s\n' "$label"
  if bash -Eeuo pipefail -c ' "$@" ' _ "$@" >"$log_dir/stage.log" 2>&1; then
    printf 'PASS: %s\n' "$label"
  else
    printf '::error::Analytics stage failed: %s (private details withheld)\n' "$label"
    return 1
  fi
}
stage 'Install system dependencies' bash -euc 'sudo apt-get update -qq && sudo apt-get install -y libcairo2 rclone'
stage 'Install analytics dependencies' python -m pip install -r requirements.txt
regression() {
VORTEX_STRICT=0 python -m unittest discover -s tests
python -m py_compile dashboard.py publish_drive.py publish_sheet.py validate_delivery.py run_original_model.py restore_model_inputs.py google_credentials.py finalize_delivery.py
}
export -f regression
stage 'Regression and compilation tests' regression
stage 'Verify existing Google authorization' python google_credentials.py
checkout_model() {
  git init -q .model-source
  git -C .model-source remote add origin https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST.git
  git -C .model-source fetch -q --depth=1 origin ecb350834cabb593ef134288659590aec6837160
  git -C .model-source checkout -q --detach FETCH_HEAD
  git clone -q --depth=1 --filter=blob:none --sparse https://github.com/lukegiuseppin/fpl.git .fpl-core
  git -C .fpl-core sparse-checkout set data
}
export -f checkout_model
stage 'Checkout canonical model and FPL Core' checkout_model
prepare_workspace() {
sudo mkdir -p /content/drive/MyDrive
sudo chown -R "$(id -u):$(id -g)" /content
archive=/content/drive/MyDrive/FPL_VORTEX_DATA/00_SOURCE_ARCHIVE/FPL_CORE
mkdir -p "$archive"
test -d "$PWD/.fpl-core/data"
ln -s "$PWD/.fpl-core/data" "$archive/data"
pip install -r .model-source/requirements-day1.txt
python - <<'PY'
import os
from pathlib import Path
root=Path(os.environ['RUNNER_TEMP'])/'colab-compat'
pkg=root/'google'/'colab'; pkg.mkdir(parents=True,exist_ok=True)
(root/'google'/'__init__.py').write_text('from pkgutil import extend_path\n__path__ = extend_path(__path__, __name__)\n')
(pkg/'__init__.py').write_text('from . import drive, output, userdata\n')
(pkg/'drive.py').write_text('from pathlib import Path\ndef mount(mountpoint, **kwargs):\n    (Path(mountpoint)/"MyDrive").mkdir(parents=True, exist_ok=True)\ndef flush_and_unmount():\n    return None\n')
(pkg/'userdata.py').write_text('import os\ndef get(name):\n    return os.environ.get(str(name), "")\n')
(pkg/'output.py').write_text('def serve_kernel_port_as_iframe(*args, **kwargs):\n    pass\ndef serve_kernel_port_as_window(*args, **kwargs):\n    pass\n')

PY
export PYTHONPATH="$RUNNER_TEMP/colab-compat"
mkdir -p /content/drive/MyDrive/elements
cp assets/logo.png /content/drive/MyDrive/elements/logo.png
}
export -f prepare_workspace
stage 'Prepare isolated model workspace' prepare_workspace
# stage runs its commands in a subshell, so persist this export here.
export PYTHONPATH="$RUNNER_TEMP/colab-compat"
stage 'Restore original model inputs read-only' python restore_model_inputs.py
stage 'Run canonical prediction model' python run_original_model.py .model-source "$RUNNER_TEMP/vortex-live-model"
generate() {
mkdir -p "$RUNNER_TEMP/vortex-output"
for f in elite_cache.json price_flow_state.json; do
  if [[ -f "output/$f" ]]; then cp "output/$f" "$RUNNER_TEMP/vortex-output/$f"; fi
done
python dashboard.py --output "$RUNNER_TEMP/vortex-output" --model-dir "$RUNNER_TEMP/vortex-live-model"
python validate_delivery.py "$RUNNER_TEMP/vortex-output"
}
export -f generate
stage 'Generate and validate all analytics' generate
stage 'Deliver and verify Google Sheet' python publish_sheet.py "$RUNNER_TEMP/vortex-output/analytics.json"
stage 'Deliver and verify Google Drive files' python publish_drive.py "$RUNNER_TEMP/vortex-output"
finalize() {
python finalize_delivery.py "$RUNNER_TEMP/vortex-output" output/delivery_receipt.json
mkdir -p output
cp -a "$RUNNER_TEMP/vortex-output/." output/
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
git add -A output/
git commit -m 'Verified complete FPL Vortex refresh [skip ci]'
}
export -f finalize
stage 'Create verified private output commit' finalize
printf 'Verified Google Sheet and Drive delivery; private output commit ready.\n'
