"""Hand-selected regression checks on the offline rules. Not a precision sample."""
import json,sqlite3,csv
from pathlib import Path
out=Path(__file__).parent
data=json.loads((out/'replay.json').read_text())['cases']
db=sqlite3.connect('file:work/dictionary-20261213T020208Z/definitions.sqlite?immutable=1',uri=True)
cases={
'fr':'ai:avoir n’:ne travaille:travailler travaillons:travailler suis:être,suivre étais:être conseils:conseil travaillais:travailler reçu:recevoir prendraient:prendre mangées:manger cheveux:cheveu chevaux:cheval yeux:œil beaux:beau vais:aller allait:aller sommes:être avaient:avoir',
'en':'ran:run went:go,wend children:child better:good,well geese:goose feet:foot mice:mouse took:take written:write takes:take women:woman gave:give did:do were:be running:run dogs:dog more:many,much most:many,much',
'de':'bin:sein ging:gehen häuser:haus wurde:werden war:sein gingen:gehen geschrieben:schreiben männer:mann bücher:buch kinder:kind läuft:laufen sind:sein die:der',
'es':'fui:ir,ser casas:casa,casar somos:ser voy:ir hice:hacer fueron:ser,ir niños:niño mejores:mejor,mejorar tienen:tener hablando:hablar íbamos:ir',
'it':'sono:essere andato:andare siamo:essere vado:andare detto:dire fatto:fare andiamo:andare uomini:uomo case:casa erano:essere'}
bad={'fr':'je:travailler avoir:faire père:mère ai:avere,⠌','de':'haben:lieben','en':'i:man went:andavo','es':'yo:amar casas:cebra','it':'avere:dare'}
with (out/'checks.csv').open('w') as fp:
 writer=csv.writer(fp);writer.writerow(['language','form','lemma','expected','before','after'])
 for kind,source in [('keep',cases),('exclude',bad)]:
  for lang,pairs in source.items():
   for pair in pairs.split():
    w,targets=pair.split(':')
    before={v for v, in db.execute('select lemma from dict_forms where lang=? and form=?',(lang,w))}
    a,b,after=data[lang+' '+w]
    assert a==len(before)
    for v in targets.split(','):
     assert b==len(after), (lang,w,"truncated test")
     writer.writerow([lang,w,v,kind,int(v in before),int(v in after)])
