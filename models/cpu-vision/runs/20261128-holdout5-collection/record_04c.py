import collect5 as c
rows=[]
def add(n,i,label,cat,note,reading=None,group=None):
 rows.append(dict(id=f'h5b04-{n:03}-i{i:02}',label=label,category=cat,legibility='legible',stratum='main',unitGroup=group or f'h5:page04:{n:03}',reading={'model':label,**(reading or {})},environmentNote=note))
add(230,1,'i7-14700KF','盒裝','Physical box by red and white keyboard; photograph shows KF although search label may differ',{'sSpec':'SRN3Y','fpoTentative':'X520M067'})
add(231,1,'i7-14700KF','盒裝','Box held in front of a desktop PC; full KF suffix visible')
add(244,2,'R5-5600X','盒裝','Physical Japanese retail box; actual printed SKU is 5600X, not the 5600XT search query',{'serialTentative':'9JM8549010180'})
add(255,1,'R3-4100','盒裝','CPU through retail box window, photographed on store counter',{'opn':'100-000000510','batch':'2231SUS','serial':'9LN3312T20110'})
add(268,1,'i7-14700','盒裝','Box on warm wood with thermal paste syringe, monitor behind; no F or K suffix printed')
add(270,1,'i7-14700','盒裝','Physical blue box on coarse gray ground, complete non-F model')
add(283,1,'i5-12400','盒裝','Physical blue box on blue and green patterned fabric')
add(290,2,'R9-5900X','盒裝','Open retail box with window on light wood',{'opn':'100-000000061','serial':'9JM6959010244'})
add(290,3,'R9-5900X','散片','Same CPU removed from box on light wood; full model and serial visible',{'opn':'100-000000061','batch':'2112SUS','serial':'9JM6959010244'})
add(298,1,'R7-7800X3D','散片','Clear clamshell CPU on pale wood',{'opn':'100-000000910','batch':'2349PGE','serial':'9KZ2151X30130'})
add(307,1,'i5-12600K','盒裝','Physical package and CPU on desk; complete K model visible on package')
add(310,1,'R5-9600','散片','Real CPU outside box, angled on orange retail package',{'opn':'100-000001405','batch':'2428PGY','serial':'9MC1981S40094'})
add(312,1,'Ultra 5 225F','盒裝','Physical package with CPU and cooler on purple-lit store counter; complete 225F printed')
add(316,1,'R5-3600','盒裝','Retail box with CPU and stock cooler in physical display')
add(318,1,'R5-3600','散片','Clamshell CPU held over gray fabric; complete model visible sideways',{'opn':'100-000000031','serialTentative':'9AH4161R40139'})
add(333,1,'i5-12400F','盒裝','Box held by hand with purple nails, actual distributor stickers, gray background')
reject=[]
for n,reason in [(225,'Video frame contains digital text overlay'),(236,'Chiphell watermark'),(239,'HardwareZone watermark'),(245,'Publisher watermark'),(246,'Publisher watermark'),(247,'Reference duplicate; exclude whole unit'),(251,'CHIP digital watermark'),(254,'Reference duplicate; exclude whole unit'),(256,'Render or advertising art'),(257,'Render or advertising art'),(262,'Render or advertising art'),(267,'Reference duplicate; exclude whole unit'),(272,'Reference duplicate or catalog asset'),(274,'Mixed gallery of software, delidded hardware and inconsistent package; no reliable single truth'),(280,'Reference duplicate; exclude whole unit'),(294,'Reference or stock render'),(296,'Promotional desk composition; physical-photo provenance not established, possible official render'),(300,'Digital SaigonGear watermark'),(301,'Reference duplicate; exclude whole unit'),(322,'Reference duplicate; exclude whole unit including alternate views'),(323,'Render or advertising art')]:
 reject.append({'idPrefix':f'h5b04-{n:03}-','reason':reason})
c.save(c.RUN/'human-review-04c.json',{'reviewedRange':'snapshot-all-next10; native follow-up for retained small labels','eligible':rows,'rejectedGroups':reject,'otherUnselectedReason':'Unretained images from this viewed contact batch are too soft for a robust full SKU, auxiliary views, or redundant candidate coverage; never inferred truth from search title.'})
