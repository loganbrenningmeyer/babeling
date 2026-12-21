import assert from "node:assert/strict";
import { spellingDifference } from "../app/(protected)/vocabulary/feature/dictation";

assert.equal(spellingDifference("  L'E\u0301COLE  ", "l’école"), null);
assert.equal(spellingDifference("Se   rend compte", "se rend compte"), null);

function errors(attempt, original, indices) {
  const diff = spellingDifference(attempt, original);
  assert.ok(diff);
  assert.deepEqual(diff.wrong, new Set(indices), attempt);
}

errors("ecole", "école", [0]);
errors("lapinn", "lapin", [5]);
errors("lpin", "lapin", []);
errors("lapon", "lapin", [3]);
errors("lepon", "lapin", [1, 3]);
errors("laXpinZ", "lapin", [2, 6]);
errors("lpaIn", "lapin", [1, 2]);
errors("كتاب", "كتابة", []);
