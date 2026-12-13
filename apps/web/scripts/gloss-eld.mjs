// Reuse the installed upload model. Keep full-gloss and two-half votes distinct.
import { DatabaseSync } from 'node:sqlite';
import { writeFileSync, appendFileSync } from 'node:fs';
import { eld } from "eld/extrasmall";
const [path, out] = process.argv.slice(2);
const db = new DatabaseSync(path, {readOnly: true});
const start = performance.now();
function reliableLanguage(words) {
  const result = eld.detect(words.join(" "));
  return result.isReliable() ? result.language : undefined;
}
const counts = {};
let buffer = '', total = 0;
writeFileSync(out, '');
for (const row of db.prepare('select lang,lemma,pos,gloss_lang,source_id,senses_json from dict_entries').iterate()) {
  const {lang,lemma,pos,gloss_lang:ed,source_id:uid,senses_json} = row;
  const pair = lang + ed;
  const c = counts[pair] ??= {total:0, reliable:0, mismatch:0, halves:0};
  for (const {gloss:g,ordinal:o} of JSON.parse(senses_json)) {
    const words = g.trim().split(/\s+/u);
    const vote = reliableLanguage(words);
    c.total++;
    if (vote) c.reliable++;
    let halves;
    if (words.length >= 10) {
      const mid = Math.floor(words.length/2);
      const first = reliableLanguage(words.slice(0,mid));
      if (first && first === reliableLanguage(words.slice(mid))) halves = first;
    }
    const reasons=[];
    if (vote && vote !== ed) { c.mismatch++; reasons.push('eld-'+vote); }
    if (halves && halves !== ed) { c.halves++; reasons.push('halves-'+halves); }
    if (reasons.length) buffer += JSON.stringify([lang,lemma,pos,ed,uid,o,g,reasons])+'\n';
    if (++total % 50000 === 0) {
      appendFileSync(out,buffer);
      buffer='';
      if(total===50000 || total%500000===0) console.log(total,performance.now()-start);
    }
  }
}
appendFileSync(out,buffer);
writeFileSync(out+'.json',JSON.stringify({total,counts,seconds:(performance.now()-start)/1000},null,2));
db.close();
