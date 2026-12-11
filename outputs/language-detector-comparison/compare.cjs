// Usage: NODE_PATH=/path/to/node_modules node compare.cjs /path/to/samples.json
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const { buildSync } = require("esbuild");
const playwright = require("playwright-core");

const entries = {
  "TinyLD Light": `import { detect } from ${JSON.stringify(path.join(path.dirname(require.resolve("tinyld/light")), "tinyld.light.browser.js"))};
    globalThis.vote = detect;`,
  "franc-min": `import { franc } from 'franc-min';
    const iso = {eng:'en', fra:'fr', deu:'de', ita:'it', spa:'es'};
    globalThis.vote = s => iso[franc(s)] || '';`,
  "ELD XS": `import { eld } from 'eld/extrasmall';
    globalThis.vote = s => { const r = eld.detect(s); return r.isReliable() ? r.language : ''; };`,
};
const samples = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = __dirname;

async function run() {
  for (const [name, contents] of Object.entries(entries)) {
    const script = buildSync({
      stdin: {contents, resolveDir: process.cwd()}, nodePaths: require.resolve.paths("eld"),
      bundle: true, minify: true, write: false, platform: "browser"
    }).outputFiles[0];
    console.log(name, "gzip bytes:", zlib.gzipSync(script.contents, {level:9}).length);
    let expected;
    for (const engine of ["chromium","firefox","webkit"]) {
      const browser = await playwright[engine].launch(engine === "chromium" ? {channel:"chrome"} : {});
      try {
        const page = await browser.newPage();
        await page.addScriptTag({content:script.text});
        const results = await page.evaluate(rows => {
          const supported = ["en","fr","de","it","es"];
          return rows.map(({text}) => {
            const words = text.split(" "), mid = Math.floor(words.length/2);
            const a = globalThis.vote(words.slice(0,mid).join(" "));
            const b = globalThis.vote(words.slice(mid).join(" "));
            return a === b && supported.includes(a) ? a : "";
          });
        }, samples);
        if (expected && results.some((r,i) => r !== expected[i])) throw Error(engine+" disagreed for "+name);
        expected = results;
        console.log(engine, browser.version(), results.length, "predictions");
      } finally {
        await browser.close();
      }
    }
    samples.forEach((row,i) => { row[name] = expected[i]; });
  }
  // Keep prediction records and source coordinates; leave corpus text in the scratch directory.
  fs.writeFileSync(path.join(out,"predictions.jsonl"),samples.map(({text,...rest}) => JSON.stringify(rest)).join("\n")+"\n");
}
run().catch(e => { console.error(e); process.exitCode=1; });
