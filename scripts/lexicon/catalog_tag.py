"""Tag one local context per distinct catalog spelling. No remote inference."""
import gzip
import json
from pathlib import Path
import sys
from itertools import islice
import spacy
from spacy.tokens import Doc
from binaryalign.tokenization.segmenter import NLP_LANGS


def tag(folder,lang):
    nlp = spacy.load(NLP_LANGS[lang],exclude=["ner","parser"])
    with gzip.open(folder/(lang+".samples.gz"),"rt") as f:
        contexts = json.load(f)
    def documents():
        it=iter(contexts.items())
        while batch:=list(islice(it, 96)):
            words,indices=[],[]
            for word,(window,index) in batch:
                indices.append((word,len(words)+index))
                words.extend(window)
                words.append(".")
            yield Doc(nlp.vocab,words=words),indices
    result={}
    for doc,indices in nlp.pipe(documents(), as_tuples=True,batch_size=8):
        for word,i in indices:
            result[word]=(doc[i].lemma_, doc[i].pos_)
    with gzip.open(folder/(lang+".tags.gz"),"wt") as f:
        json.dump(result,f,ensure_ascii=False)
    print(lang,len(result),flush=True)


if __name__=="__main__":
    tag(Path(sys.argv[1]),sys.argv[2])
