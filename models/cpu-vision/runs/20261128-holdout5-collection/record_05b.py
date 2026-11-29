import collect5 as c
rows=[]
def add(n,i,label,cat,note,reading=None,stratum='main'):
 rows.append(dict(id=f'h5b05-{n:03}-i{i:02}',label=label,category=cat,legibility='notLegible' if stratum=='notLegibleSupportedCpu' else 'legible',stratum=stratum,unitGroup=f'h5:page05:{n:03}',reading=reading or ({'model':label} if label else {}),environmentNote=note))
add(24,3,'i5-12600KF','散片','Installed CPU close-up, complete KF suffix',{'model':'i5-12600KF','sSpec':'SRL4U','fpo':'X215N922'})
add(25,4,'i5-12600KF','散片','CPU under contact frame on motherboard, complete KF suffix',{'model':'i5-12600KF','sSpec':'SRL4U','fpo':'V228F957'})
add(30,1,'i7-13700K','盒裝','Physical box and clamshell CPU on motherboard package over wood floor')
add(32,3,'i7-13700K','盒裝','Physical box against pale wood cabinet')
add(33,2,'i7-13700K','盒裝','Physical blue box on white surface')
add(35,1,'R7-5800XT','散片','Clamshell CPU on dark fabric under warm light; full XT suffix visible, serial too faint',{'model':'R7-5800XT','opn':'100-000001582','batchTentative':'2429SUS'})
add(36,2,'R7-5800XT','盒裝','Physical top package label photographed sideways on wooden table',{'model':'R7-5800XT','serial':'9AET757R40034'})
add(38,1,'R7-5800XT','盒裝','CPU visible through original box window, held over wood',{'model':'R7-5800XT','opn':'100-000001582','serialTentative':'9AE4638R40173'})
add(39,1,'Ultra 5 245K','散片','CPU held between fingers against blue background; actual K model, search query was non-K',{'model':'Ultra 5 245K','sSpec':'SRQCT','fpo':'L434G499'})
add(40,3,'Ultra 5 245K','盒裝','Physical side package sticker on wood; actual K model, search query was non-K',{'model':'Ultra 5 245K','sSpec':'SRQCT','fpo':'L439G051','serial':'M4862CV103196'})
add(42,1,'R7-8700F','散片','Loose CPU on dark fabric above wood edge',{'model':'R7-8700F','opn':'100-000001590','batch':'2517SUY','serialTentative':'9ABP142R30067'})
add(43,2,'R7-8700F','散片','Close photograph of CPU markings; alternate gallery view is installed CPU',{'model':'R7-8700F','opn':'100-000001590','batch':'2410SUY','serial':'9MC0989040027'})
add(30,3,None,'非CPU','Open motherboard with empty socket in box, physical photograph',stratum='nonCpu')
add(24,1,None,'非CPU','Physical ASUS motherboard retail box on patterned desk mat',stratum='nonCpu')
add(29,1,None,'盒裝','Wide physical component kit; full CPU SKU too small for robust visual reading',stratum='notLegibleSupportedCpu')
reject=[]
for n,reason in [(20,'Catalog render'),(26,'Strong blur treatment; cannot establish unedited original photograph'),(28,'Screen photograph of Amazon product advertisement'),(31,'Installed tower cooler hides CPU; not a clean non-CPU negative'),(37,'Serial/barcode region appears digitally erased on package sticker'),(41,'Distinct rectangular smearing over serial line')]:reject.append({'idPrefix':f'h5b05-{n:03}-','reason':reason})
c.save(c.RUN/'human-review-05b.json',{'reviewedRange':'snapshot-all-next13 all contact pages and selected native follow-ups','eligible':rows,'rejectedGroups':reject,'otherUnselectedReason':'Unselected views are auxiliary, soft, contain software screens, or repeat already sufficient gallery/unit coverage'})
