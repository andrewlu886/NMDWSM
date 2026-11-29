import collect5 as c
rows=[]
def add(n,i,label,cat,note,reading=None,group=None):
 rows.append(dict(id=f'h5b04-{n:03}-i{i:02}',label=label,category=cat,legibility='legible',stratum='main',unitGroup=group or f'h5:page04:{n:03}',reading={'model':label,**(reading or {})},environmentNote=note))
add(337,1,'i5-14600KF','盒裝','Single blue physical box on wood; alternate gallery image contains different K/KF packages and is excluded')
add(340,2,'R7-5800X3D','散片','CPU in clamshell on gray fabric',{'opn':'100-000000651','batch':'2251PGS','serial':'9KQ8244X20372'})
add(340,4,'R7-5800X3D','盒裝','Same unit retail box label on gray fabric',{'serial':'9KQ8244X20372'})
add(348,1,'R7-9700X','散片','CPU in clamshell beside certificate on pale fabric; serial too faint to assert')
add(365,2,'R9-9900X3D','盒裝','PayMore physical package close-up, complete model on factory sticker',{'serial':'9MQ8446S50030'})
add(374,1,'i3-12100','盒裝','Physical box on wood desk, full non-F model')
add(380,1,'Ultra 7 270K Plus','盒裝','Physical black box with worn corners on patterned white fabric')
add(387,1,'Ultra 7 270K Plus','盒裝','Physical black box on dark textured desk, small edge wear; distinct from catalog white-background render')
add(392,1,'i5-13400','盒裝','Physical package and CPU against turquoise background; image 393 is same CPU/session',{'sSpec':'SRMBP','fpo':'L233E395'},'h5:photo04:392-393')
add(396,1,'i5-13400','盒裝','CPU box on motherboard package on wood floor')
add(400,1,'R7-9800X3D','散片','Clamshell CPU and physical inserts on dark striped wood, complete model visible')
add(405,1,'R7-9800X3D','散片','Clamshell CPU on clear stand, blue-lit table and RGB PC behind',{'opn':'100-000001084','batch':'2428PGY','serial':'F411254U40003'})
add(408,1,'R5-4500','散片','CPU clamshell on wood, complete model visible',{'opn':'100-000000644','batch':'2417PGS','serial':'9MF4696Q40160'})
add(413,3,'R5-5600GT','盒裝','Unannotated physical top sticker view; annotated image 413-i01 excluded separately',{'serial':'9ABG805X30395'})
add(415,1,'R5-5600GT','散片','CPU held above red mat and RGB keyboard',{'opn':'100-000001488','batch':'2347SUS','serial':'9ABJ321X30010'})
add(423,1,'R5-8500G','盒裝','Physical CPU through box window on wood, metal container behind',{'opn':'100-000000931','serialTentative':'YB03235X10173'})
add(425,1,'R5-8500G','盒裝','Physical retail box on Japanese store counter with printed sales leaflets')
add(426,1,'R5-8500G','盒裝','Physical package at shop counter, complete model through window',{'opn':'100-000000931','batch':'2350SUY','serialTentative':'9ACC658X30487'})
add(454,1,'i5-12500','盒裝','Worn physical blue box on cluttered white desk, full non-F SKU')
reject=[]
for n,reason in [(336,'News repost of eBay listing; original photographer/old-source relation unresolved'),(347,'Review repost; photographic original source unresolved'),(352,'Full SKU not visible on front package'),(353,'Full SKU not visible; same underlying photo as355'),(355,'Same photo as353; full SKU not visible'),(357,'News repost of third-party kit photograph; original source unresolved'),(362,'Multiple CPUs in one frame, one unreadable; no single-unit truth'),(373,'HACOM digital watermark'),(384,'Reference duplicate and render'),(395,'Reference match in alternate view; exclude whole unit'),(397,'Digital photographer credit at lower left'),(401,'LASER watermark'),(407,'Catalog presentation, unsupported physical-photography provenance'),(409,'Added shop logo'),(418,'Reference duplicate; exclude whole unit'),(420,'Multiple CPU packages in one frame'),(421,'Digital collage and red serial redaction'),(429,'No visible complete CPU model'),(433,'Multiple tray CPUs and no reliable single truth'),(434,'Manufacturing/OPN line malformed and appears retouched; cannot establish unmodified physical photograph'),(435,'Project page reuses review-style photograph; original photographic source unresolved'),(438,'Plain OEM package with no full model visible'),(443,'Digital mosaic over CPU identity'),(449,'Multiple CPU tray with no single selected unit'),(453,'Reference match; exclude whole unit')]:
 reject.append({'idPrefix':f'h5b04-{n:03}-','reason':reason})
reject.extend([{'idPrefix':'h5b04-337-i02','reason':'Different K and KF units in same frame'},{'idPrefix':'h5b04-413-i01','reason':'Added red 5600GT text overlay'}])
c.save(c.RUN/'human-review-04d.json',{'reviewedRange':'snapshot-all-next11, all five contact pages and native follow-ups','eligible':rows,'rejectedGroups':reject,'otherUnselectedReason':'Auxiliary/soft views, duplicate gallery coverage, or quota pool redundancy; labels never taken from search query.'})
