// Run with Node 22.18+ from the Babeling repository.
import assert from "node:assert/strict";
import { readerUnit } from "../apps/web/app/(protected)/documents/feature/lib/readerUnit.ts";
const page = {
  readerAlignmentVersion: 4,
  align: {
    srcToTgt: { 0: [2, 3], 4: [8, 9], 6: [8, 9] },
    tgtToSrc: { 2: [0], 3: [0], 8: [4, 6], 9: [4, 6] }
  }
};
for (const swapped of [false, true]) {
  assert.deepEqual(readerUnit(page, swapped, swapped, 3), [3, 2]);
  assert.deepEqual(readerUnit(page, !swapped, swapped, 6), [6, 4]);
  assert.deepEqual(readerUnit(page, !swapped, swapped, 2), [2]);
  assert.deepEqual(readerUnit({ ...page, readerAlignmentVersion: 5 }, swapped, swapped, 3), [3, 2]);
  for (const readerAlignmentVersion of [undefined, 0, 1, 2, 3, 6]) {
    assert.deepEqual(readerUnit({ ...page, readerAlignmentVersion }, swapped, swapped, 3), [3]);
  }
}

// Optionally replay the integrated Python evaluation through the actual web helper.
if (process.argv[2]) {
  const { readFileSync } = await import("node:fs");
  let count = 0;
  for (const line of readFileSync(process.argv[2], "utf8").trim().split("\n")) {
    const row = JSON.parse(line);
    for (const { pilot: [srcToTgt, tgtToSrc] } of row.pred) {
      const alignment = { readerAlignmentVersion: 5, align: { srcToTgt, tgtToSrc } };
      for (const [side, words] of row.tokens.entries()) {
        const links = side === 0 ? srcToTgt : tgtToSrc;
        for (const i of words.keys()) {
          const members = readerUnit(alignment, !side, false, i);
          assert.equal(members[0], i);
          assert.deepEqual(members, readerUnit(alignment, !!side, true, i));
          for (const j of members) assert.deepEqual(links[i], links[j]);
          count++;
        }
      }
    }
  }
  console.log(count, "token interactions checked in both pane orientations");
}
