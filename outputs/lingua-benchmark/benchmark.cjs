// Run alongside @zkorum/lingua-wasm@1.8.0 with Node 22+.
const { LanguageDetectorBuilder } = require('@zkorum/lingua-wasm');
const { existsSync, readFileSync } = require('node:fs');
const books = { English:[1342,2701], French:[17489,13951], German:[7205,2407],
  Italian:[1012,52484], Spanish:[2000,17013], Portuguese:[16425], Dutch:[17554], Finnish:[50303] };
const supported = Object.keys(books).slice(0,5);
const samples = [];
async function loadBook(id, lang) {
  const url = 'https://www.gutenberg.org/cache/epub/'+id+'/pg'+id+'.txt';
  let raw;
  if (existsSync(id+'.txt')) raw = readFileSync(id+'.txt','utf8');
  else {
    const res = await fetch(url);
    if (!res.ok) throw Error(url+' '+res.status);
    raw = await res.text();
  }
  if (!raw.includes('Language: '+lang)) throw Error('Unexpected metadata '+id);
  const body = raw.split(/^\*\*\* START OF .*?\*\*\*/mi)[1]?.split(/^\*\*\* END OF /mi)[0];
  if (!body) throw Error('Missing book markers '+id);
  return body.trim().split(/\s+/u);
}
async function main() {
  for (const [lang, ids] of Object.entries(books)) {
    for (const id of ids) {
      const words = await loadBook(id,lang);
      for (let i=1;i<=10;i++) {
        const start = Math.floor(words.length*i/11);
        for (const n of [2,10,50]) {
          if (supported.includes(lang) || n===50)
            samples.push({id,i,lang,n,group:supported.includes(lang)?n+' words':lang,text:words.slice(start,start+n).join(' ')});
        }
      }
    }
  }
  const passages=samples.filter(x=>supported.includes(x.lang)&&x.n===50);
  for(let i=0;i<50;i++) {
    const a=passages[2*i], b=passages[(2*i+20)%passages.length];
    samples.push({group:'mixed',lang:null,text:[...a.text.split(' ').slice(0,25),...b.text.split(' ').slice(0,25)].join(' ')});
  }
  for(const candidates of [supported,[...supported,'Portuguese','Dutch']]) {
    const detector=LanguageDetectorBuilder.fromLanguages(...candidates).build();
    const totals={};
    for(const {group,lang,text} of samples) {
      const [top]=detector.computeLanguageConfidenceValues(text);
      const stats=totals[group]??={total:0,highScore:0,correctSuggestions:0,wrongSuggestions:0};
      stats.total++;
      if(top.value<0.9) continue;
      stats.highScore++;
      if(!supported.includes(top.language)) continue;
      if(top.language===lang) stats.correctSuggestions++; else stats.wrongSuggestions++;
    }
    console.log(candidates.join(', '));console.table(totals);
    const consensus = {};
    for (const {group,lang,text} of samples) {
      const words = text.trim().split(/\s+/u);
      if (words.length < 40) continue;
      const half = Math.floor(words.length/2);
      const winners = [words.slice(0,half), words.slice(half)].map(part =>
        detector.computeLanguageConfidenceValues(part.join(' '))[0]);
      const first = winners[0];
      const stats = consensus[group] ??= {total:0, correct:0,wrong:0};
      stats.total++;
      if (supported.includes(first.language) && winners.every(w => w.language===first.language && w.value>=0.9)) {
        if (first.language===lang) stats.correct++; else stats.wrong++;
      }
    }
    console.log('Both halves agree above threshold');console.table(consensus);
    detector.free();
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
