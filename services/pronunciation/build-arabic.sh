#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
cache="${SILMA_CACHE:-../../outputs/silma-pilot}"
mkdir -p "$cache/silma" "$cache/vocosmodel"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp requirements.lock Arabic.Dockerfile worker.py arabic_policy.py silma_worker.py "$stage/"
revision=2d9ee870b14da9a049fa19391a15296fcb29c5f8
if ! git -C "$cache/source" cat-file -e "$revision^{commit}" 2>/dev/null; then
 git clone https://github.com/SILMA-AI/silma-tts.git "$cache/source"
fi
git -C "$cache/source" archive "$revision" src/silma_tts LICENSE | tar -x -C "$stage"
mv "$stage/src/silma_tts" "$stage/"
mv "$stage/LICENSE" "$stage/silma_tts/"
find "$stage/silma_tts" -name '*.wav' ! -name silma-ref-voice-commercial.wav -delete
# No NeMo or CATT inference. Input is already vocalized.
sed -i.bak '/^from nemo_text_processing/d; /^from catt_tashkeel/d' "$stage/silma_tts/infer/utils_infer.py"
rm "$stage/silma_tts/infer/utils_infer.py.bak"
sed -i.bak "/^from cached_path/d" "$stage/silma_tts/api.py"
rm "$stage/silma_tts/api.py.bak"
mkdir "$stage/silma" "$stage/vocosmodel"
asset(){
 if [ ! -f "$cache/$1" ]; then
   curl --retry 3 -fsSL "https://huggingface.co/$2/resolve/$3/${1##*/}" -o "$cache/$1.part"
   mv "$cache/$1.part" "$cache/$1"
 fi
 echo "$4  $cache/$1" | shasum -a 256 -c -
 cp "$cache/$1" "$stage/$1"
}
model=226dd7a65cadf51f9a6dbe3953fc89003b3844d5
vocos=0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21
asset silma/model.pt silma-ai/silma-tts "$model" f43256d0b78b8803c638aed0875da5a4b372b4a784690a0156e5baff14f7336c
asset silma/vocab.txt silma-ai/silma-tts "$model" 5c2ffc48802a52bbdf715dacf1d6519d3fee96e391aef690261963a692b8e661
asset vocosmodel/config.yaml charactr/vocos-mel-24khz "$vocos" da9033922f969a47f0c160010226919e59f27761fd5066f3828d46de6650b0fc
asset vocosmodel/pytorch_model.bin charactr/vocos-mel-24khz "$vocos" 97ec976ad1fd67a33ab2682d29c0ac7df85234fae875aefcc5fb215681a91b2a
cd "$stage"
image=babeling-pronunciation:arabic
docker buildx build --platform linux/amd64 --load -f Arabic.Dockerfile -t "$image" .
docker run --rm --platform linux/amd64 --network none "$image" python -c 'from silma_worker import Renderer; Renderer("cpu"); print("Offline model ready")'
