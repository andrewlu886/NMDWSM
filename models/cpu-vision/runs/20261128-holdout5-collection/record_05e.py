import collect5 as c
rows=[]
def add(n,i,label,cat,note,reading=None,stratum='main'):
 rows.append(dict(id=f'h5b05-{n:03}-i{i:02}',label=label,category=cat,legibility='notLegible' if stratum=='notLegibleSupportedCpu' else 'legible',stratum=stratum,unitGroup=f'h5:page05:{n:03}',reading=reading or ({'model':label} if label else {}),environmentNote=note))
add(120,2,'R5-8400F','盒裝','Physical retail box on pale table, complete F model visible through small window; small text deserves priority in independent review',{'model':'R5-8400F','serial':'9MQ4793R50020'})
add(120,3,'R5-8400F','散片','Same CPU in clamshell on pale table',{'model':'R5-8400F','opn':'100-000001591','batch':'2518PGE','serial':'9MQ4793R50020'})
add(128,1,'Ultra 5 250K Plus','盒裝','Worn physical black retail box on wood')
add(129,1,'Ultra 5 250K Plus','盒裝','CPU visible through physical box window on white cloth',{'model':'Ultra 5 250K Plus','sSpec':'SA4UZ','fpo':'V628H706'})
add(131,2,'R7-7800X3D','盒裝','Physical factory label close-up in front of plant pot; full model visible at frame edge')
add(137,3,'R5-5500','散片','Installed AM4 CPU, full non-G model',{'model':'R5-5500','opn':'100-000000457','batch':'2340SUS','serial':'9AAZ731V30329'})
add(141,3,'i5-12600K','盒裝','Physical bottom factory label on wood desk by red patterned mat',{'model':'i5-12600K','sSpec':'SRL4T','fpo':'X342P366','serial':'U3H83F0102377'})
add(143,1,'i5-12600K','散片','Clamshell CPU on cream paper under dim light',{'model':'i5-12600K','sSpec':'SRL4T','fpo':'X438P257'})
add(145,4,'AMD A8-9600','散片','Actual unsupported A8-9600 on dark striped wood; search query was Ryzen59600',{'model':'AMD A8-9600','opn':'AD9600AGM44AB','batch':'1907PGS','serial':'9HL760AN90105'},stratum='unsupportedCpu')
add(146,1,'Ultra 5 225F','散片','CPU on dark woven fabric, complete F suffix',{'model':'Ultra 5 225F','sSpec':'SRQD2','fpo':'X517L121'})
add(155,1,'i9-12900KF','散片','Clamshell CPU on wood, complete KF suffix',{'model':'i9-12900KF','sSpec':'SRL4J','fpo':'V204I892'})
add(156,3,'i9-12900KF','散片','Loose CPU on pale gray surface',{'model':'i9-12900KF','sSpec':'SRL4J','fpo':'V203I056'})
add(156,1,'i9-12900KF','盒裝','Same unit blue retail box on light surface',{'model':'i9-12900KF','fpo':'V203I056'})
add(160,1,'Ultra 7 265K','盒裝','Physical black box casts shadow on peach background')
add(137,4,None,'非CPU','Two physical Corsair DIMMs on motherboard box',stratum='nonCpu')
add(146,3,None,'非CPU','Physical Intel stock cooler on bright green cloth',stratum='nonCpu')
add(159,1,None,'非CPU','Physical Aorus motherboard retail box on pale fabric',stratum='nonCpu')
reject=[]
for n,reason in [(125,'Black digital identity redaction'),(136,'Cooler hides CPU, no readable complete truth'),(149,'Digital identity redaction'),(150,'CPU hidden below cooler; no single readable physical SKU'),(158,'Data Matrix/identity region apparently removed; cannot establish unmodified image')]:reject.append({'idPrefix':f'h5b05-{n:03}-','reason':reason})
c.save(c.RUN/'human-review-05e.json',{'reviewedRange':'snapshot-all-next16 all ten contact pages and selected native views','eligible':rows,'rejectedGroups':reject,'otherUnselectedReason':'Model-unreadable views, auxiliary images or same-model/unit pool surplus; challenge scope is separate'})
