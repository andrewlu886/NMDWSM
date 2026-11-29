import review_helpers6 as h
import collect6 as c
choices={}
def a(k,label,cat,reading,note):choices['h6b02-'+k]=(label,cat,'unsupportedCpu',reading,note)
a('161-i01','R5-3600X','散片',{'model':'AMD Ryzen 5 3600X','opn':'100-000000022','serial':'9HR0708T90169'},'Physical CPU installed in AM4 socket, model including X readable')
a('163-i01','R5-3600X','散片',{'model':'AMD Ryzen 5 3600X','opn':'100-000000022','serial':'Y929938R90104'},'Physical CPU on pink foam, full X suffix readable')
a('166-i01','Athlon 3000G','散片',{'model':'AMD Athlon 3000G','opn':'YD3000C6M2OFH','serial':'4647344V10559'},'Pale printed lid on black foam in open blue box; entire 3000G readable')
a('167-i01','Athlon 3000G','盒裝',{'model':'AMD Athlon 3000G'},'White physical retail package, top sticker shows complete model')
a('169-i01','Athlon 3000G','散片',{'model':'AMD Athlon 3000G','opn':'YD3000C6M2OFH','serial':'Y940343S10533'},'Physical CPU on dark textured surface, full model legible')
a('171-i01','Pentium G4560','散片',{'model':'Intel Pentium G4560','sspec':'SR32Y','fpo':'X645D305'},'CPU on white desk with thermal paste residue')
a('173-i01','Pentium G4560','散片',{'model':'Intel Pentium G4560','sspec':'SR32Y','fpo':'X722C180'},'Smaller CPU on desk with light falloff, complete model legible')
a('174-i04','Pentium G4560','盒裝',{'model':'Intel Pentium G4560'},'Scuffed physical blue box, G4560 on front')
a('175-i01','Celeron G5905','散片',{'model':'Intel Celeron G5905','sspec':'SRK27','fpo':'V122G344'},'Physical CPU clamshell on wood, model readable')
a('176-i02','Celeron G5905','盒裝',{'model':'Intel Celeron G5905','sspec':'SRK27','fpo':'X341M766','serial':'U3FR912001583'},'Physical side label fully visible, complete SKU and batch')
rows=c.read(c.RUN/'review-snapshot02e.json')
rejects={r['id']:'Contact sheet reviewed; quota reserve, extra same-listing view, other hardware/whole computer, or complete CPU SKU not visible' for r in rows if r['id'] not in choices}
for k in ['161-i02','164-i03','164-i04','168-i03','183-i02','195-i03','195-i04','197-i03','200-i03','208-i03']:rejects['h6b02-'+k]='Screenshot or photographed screen; not eligible physical CPU photograph'
for k in ['199-i03','199-i04']:rejects['h6b02-'+k]='Promotional diagram/render with digital text; not real photograph'
h.annotate('02e',choices,rejects)
