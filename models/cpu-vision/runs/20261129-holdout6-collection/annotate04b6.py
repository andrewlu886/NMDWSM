import review_helpers6 as h
import collect6 as c
choices={
 'h6b04-113-i01':('R9-7950X','盒裝','main',{'model':'AMD Ryzen 9 7950X'},'Physical box window on gray floor; complete7950X visible at original size'),
 'h6b04-117-i02':('R9-9950X','盒裝','main',{'model':'AMD Ryzen 9 9950X','serialTentative':'9AN84316D0438'},'Upside-down physical box sticker on wood; entire model visible; tiny serial tentative'),
 'h6b04-082-i03':('i5-8600K','散片','unsupportedCpu',{'model':'Intel Core i5-8600K','sspec':'SR3QU','fpo':'L731C503'},'Actual8600K in motherboard socket, acquisition hint250KF Plus was not truth'),
}
rows=c.read(c.RUN/'review-snapshot04b.json')
rejects={r['id']:'Contact sheet reviewed; reserve after100-core target, extra source/unit view, other hardware, or incomplete photo-level SKU' for r in rows if r['id'] not in choices}
rejects['h6b04-095-i01']='Promotional text composite, not plain physical photograph'
rejects['h6b04-107-i01']='Rendered bundle image'
rejects['h6b04-118-i03']='Digital white redaction on serial label'
h.annotate('04b',choices,rejects)
out=[]
for id,label,cat,reading,note in [
 ('h6b02-148-i04','R5-1600X','盒裝',{'model':'AMD Ryzen 5 1600X','serial':'9R79434R70302'},'Physical box SKU label; same unit as148-i02, not independent'),
 ('h6b02-157-i02','R7-2700X','散片',{'model':'AMD Ryzen 7 2700X','serial':'9HI1961W80429'},'Physical CPU on dark fabric; same unit as157-i03 box label, not independent'),
]:
 r=c.read(c.RUN/'download-records'/(id+'.json'))
 q={**r,'visualLabel':label,'label':label,'category':cat,'stratum':'unsupportedCpu','legibility':'legible','reading':reading,'note':note,'environmentNote':note,'humanReviewed':True,'nativeInspected':True,'status':'eligible-pending-identity-and-caps','reviewBorderline':False,'evaluationBucket':'challenge-unsupportedCpu','unitGroup':'identity:'+label+':serial:'+reading['serial']}
 out.append(q)
c.save(c.RUN/'human-review-zz-extra-unsupported.json',out)
