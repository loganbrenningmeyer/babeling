"""Bilingual checks on locally rescored clauses. Save the final reviewed patch."""
import json
from build import OUT,read,dump,reverse,sparse
from api.schemas.align import AlignResponse
from collections import defaultdict
# Page-local indices are pinned to the candidate. These correct specific reviewed taps.
adjust={
'grimms-maerchen/147/es':('191-189 195-191 196-193 197-192',''),
'grimms-maerchen/152/es':('53-55 54-56',''),
'grimms-maerchen/170/es':('162-158 164-160 165-161 170-166',''),
'effi-briest/330/fr':('269-293 269-295',''),
'una-donna/103/en':('50-62 53-65 53-66 53-68',''),
'i-promessi-sposi/170/en':('9-10 13-11 13-13 15-18','15-17'),
'i-promessi-sposi/170/fr':('9-12 13-15 15-20 24-32','15-19'),
'i-promessi-sposi/170/de':('9-10 13-13 13-14 13-15',''),
'faust/89/it':('188-186 231-235 231-236 231-237','188-187 232-243'),
'faust/124/es':('54-63 55-63 110-127 114-133 120-140','50-35 50-51'),
'cyrano-de-bergerac/75/en':('240-239 243-243 244-242 244-244 333-342 335-343 335-344 353-363 356-365',''),
'cyrano-de-bergerac/75/de':('240-245 243-248 353-364 356-366',''),
'cyrano-de-bergerac/75/es':('240-242 243-244 353-360 356-362',''),
'cyrano-de-bergerac/75/it':('240-230 243-232 353-338 356-340',''),
}
def run():
    data=read(OUT/'exceptions-final.json')
    for key,(add,remove) in adjust.items():
        r=data[key];a=r['payload']
        pairs={(int(i),j) for i,js in a['align']['srcToTgt'].items() for j in js}
        for token in remove.split():pairs.remove(tuple(map(int,token.split('-'))))
        for token in add.split():
            i,j=map(int,token.split('-'))
            assert a['src']['sentIds'][i]==a['tgt']['sentIds'][j]
            pairs.add((i,j))
        fwd=defaultdict(list);rev=defaultdict(list)
        for i,j in sorted(pairs):fwd[str(i)].append(j);rev[str(j)].append(i)
        a['align']={'srcToTgt':fwd,'tgtToSrc':rev}
        r['reviewed_additions']=add;r['reviewed_removals']=remove
        r['remaining_sparse']=sorted(sparse(a))
    (OUT/'reviewed-exceptions.json').write_text(dump(data))
if __name__=='__main__':run()
