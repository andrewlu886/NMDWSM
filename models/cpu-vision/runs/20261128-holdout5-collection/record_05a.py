import collect5 as c
rows=[]
def add(n,i,label,cat,note,reading=None,stratum='main',group=None):
 rows.append(dict(id=f'h5b05-{n:03}-i{i:02}',label=label,category=cat,legibility='notLegible' if stratum=='notLegibleSupportedCpu' else 'legible',stratum=stratum,unitGroup=group or f'h5:page05:{n:03}',reading=reading or ({'model':label} if label else {}),environmentNote=note))
rows.append(dict(id='h5b04-456-i01',label='i5-12500',category='盒裝',legibility='legible',stratum='main',unitGroup='h5:page04:456',reading={'model':'i5-12500'},environmentNote='Physical blue package with distributor barcode on white surface'))
add(5,2,'i9-14900KS','盒裝','CPU visible through physical box window, warm reflected light',{'model':'i9-14900KS','sSpec':'SRN7R','fpo':'L417F203'})
add(8,2,'i9-14900KS','盒裝','Physical worn package sticker on dark surface',{'model':'i9-14900KS','sSpec':'SRN7R','fpo':'X340M992','serial':'U3E54F3204874'})
add(9,3,'i9-14900KS','盒裝','Physical bottom package sticker over dark striped wood',{'model':'i9-14900KS','sSpec':'SRN7R','fpo':'X405Q344','serial':'U4F955J100905'})
add(13,2,'R9-7900X','盒裝','Top package sticker on dark desk with yellow physical price sticker',{'model':'R9-7900X','serial':'9LS8441X20309'})
add(14,3,'R9-7900X','散片','Loose CPU on gray fabric; actual complete printed model',{'model':'R9-7900X','opn':'100-000000589','batch':'2238SUE','serial':'9LP9707U20008'})
add(16,3,'i7-13700K','散片','Clamshell CPU beside physical booklet on wood; actual K model, search query was non-K',{'model':'i7-13700K','sSpec':'SRMB8','fpo':'X238L391'})
add(16,1,'i7-13700K','盒裝','Same CPU retail box on wood, actual K model, search query was non-K',{'model':'i7-13700K','fpo':'X238L391'})
add(18,3,'R9-7900X3D','散片','Clamshell CPU on printed physical world-map desk mat',{'model':'R9-7900X3D','opn':'100-000000909','batch':'2312PGY','serial':'9KS3175Q30074'})
add(19,1,'R9-7900X3D','散片','Used CPU close-up above physical printed package, no digital overlay',{'model':'R9-7900X3D','opn':'100-000000909','batch':'2311PGY','serial':'9KR0199Q30184'})
add(6,3,None,'散片','Rear CPU contacts before physical store sign, model invisible',stratum='notLegibleSupportedCpu')
add(7,2,None,'非CPU','ASUS motherboard retail box, photographed physically',stratum='nonCpu')
add(12,1,None,'盒裝','Box-window CPU full SKU too soft to distinguish; no truth inferred from page title',stratum='notLegibleSupportedCpu')
reject=[{'idPrefix':'h5b04-459-','reason':'Reference duplicate; exclude whole unit'},{'idPrefix':'h5b04-460-','reason':'Same underlying 12500 scene as459, reference leakage and multiple SKUs'}]
for n,reason in [(1,'Catalog renders and computer-screen photographs'),(2,'Digitally smeared identity on package'),(3,'Advertising overlay and gallery reference match; conservative whole-unit exclusion'),(4,'Firmware screen, no physical CPU truth'),(15,'Screens or digitally redacted motherboard package'),(17,'Catalog renders')]:reject.append({'idPrefix':f'h5b05-{n:03}-','reason':reason})
c.save(c.RUN/'human-review-05a.json',{'reviewedRange':'snapshot-all-next12 all five contact pages and retained native views','eligible':rows,'rejectedGroups':reject,'otherUnselectedReason':'Auxiliary/soft views, extra unit views, screen/software or candidate-pool redundancy'})
