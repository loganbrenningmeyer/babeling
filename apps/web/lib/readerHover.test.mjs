import assert from "node:assert/strict";
import test from "node:test";
import { createJiti } from "jiti";

const { readerHover } = await createJiti(import.meta.url).import("../app/(protected)/documents/feature/lib/readerHover.ts");

const page = {
  readerAlignmentVersion: 5,
  align: { srcToTgt: { 0: [4], 1: [4] }, tgtToSrc: { 4: [0, 1] } },
};

for (const swapped of [false, true]) {
  test("hover follows reciprocal groups and clears both panes, swapped " + swapped, () => {
    const hover = readerHover(page, swapped);
    let original, translated;
    const source = swapped ? hover.target : hover.source;
    const target = swapped ? hover.source : hover.target;
    const stop = source.subscribe(ids => { original = ids; });
    const fromOriginal = swapped ? hover.onTargetHover : hover.onSourceHover;
    const fromTranslation = swapped ? hover.onSourceHover : hover.onTargetHover;
    fromOriginal(1);
    target.subscribe(ids => { translated = ids; });
    assert.deepEqual(original, [1, 0]);
    assert.deepEqual(translated, [4]);
    fromTranslation(4);
    assert.deepEqual(original, [0, 1]);
    assert.deepEqual(translated, [4]);
    fromTranslation(null);
    assert.deepEqual(original, []);
    assert.deepEqual(translated, []);
    stop();
    fromOriginal(0);
    assert.deepEqual(original, []);
    assert.deepEqual(translated, [4]);
    fromTranslation(7);
    assert.deepEqual(original, []);
    assert.deepEqual(translated, [7]);
  });
}
