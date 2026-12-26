#!/bin/bash
set -eu
cd ~/work/b4-mfa345
export PATH=$HOME/work/alice-align-1222/mfaenv/bin:$PATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
base=$HOME/Documents/MFA/pretrained_models
python - <<'PY'
from pathlib import Path
import soundfile as sf
for f in Path('.').glob('*/*/*.flac'):
 x,s=sf.read(f)
 sf.write(f.with_suffix('.wav'),x,s,subtype='PCM_24')
 f.unlink()
PY
align_group(){
 local g=$1 d=$2 a=$3
 local extra=""
 if [ -f "$base/g2p/$d.zip" ]; then extra="--g2p_model_path $base/g2p/$d.zip"; fi
 MFA_ROOT_DIR=$PWD/tmp-$g mfa align "$g" "$base/dictionary/$d.dict" "$base/acoustic/$a.zip" "out-$g" --output_format json -j 2 $extra > "$g.log" 2>&1
}
align_group deDE german_mfa german_mfa &
(align_group frFR french_mfa french_mfa; align_group enGB english_uk_mfa english_mfa) &
(align_group esMX spanish_latin_america_mfa spanish_mfa; align_group esES spanish_spain_mfa spanish_mfa) &
align_group itIT italian_cv italian_cv &
wait
