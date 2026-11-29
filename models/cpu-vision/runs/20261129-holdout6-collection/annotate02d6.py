import review_helpers6 as h
import collect6 as c
choices={}
def a(k,label,cat,s,reading,note):choices['h6b02-'+k]=(label,cat,s,reading,note)
a('118-i01','R9-5900X','散片','main',{'model':'AMD Ryzen 9 5900X'},'Sideways CPU held in palm; full 5900X visible, serial too faint to certify')
a('127-i01','i5-10600K','散片','unsupportedCpu',{'model':'Intel Core i5-10600K'},'Physical CPU on blue box; full model visible at native resolution')
a('129-i01','i5-10600K','散片','unsupportedCpu',{'model':'Intel Core i5-10600K','sspec':'SRH6R','fpo':'X247L008'},'Physical clamshell, circled mark drawn on IHS')
a('137-i03','i7-7700K','散片','unsupportedCpu',{'model':'Intel Core i7-7700K','sspec':'SR33A','fpo':'L722B381','fpoCertain':False},'In socket with thermal paste residue, model complete; small FPO uncertain')
a('138-i01','i7-7700K','散片','unsupportedCpu',{'model':'Intel Core i7-7700K','sspec':'SR33A','fpo':'L642C533'},'In socket, sideways orientation, full model visible')
a('140-i03','i7-6700K','散片','unsupportedCpu',{'model':'Intel Core i7-6700K','sspec':'SR2L0','fpo':'X624C482'},'Physical socket on red-black motherboard; K suffix legible at native resolution')
a('145-i01','R5-1600','散片','unsupportedCpu',{'model':'AMD Ryzen 5 1600','opn':'YD1600BBM6IAE','batch':'UA1717PGS','serial':'9R74804P70189','serialCertain':False},'Physical used CPU on wood; entire 1600 model visible; tiny serial uncertain')
a('148-i02','R5-1600X','散片','unsupportedCpu',{'model':'AMD Ryzen 5 1600X','opn':'YD160XBCM6IAE','serial':'9R79434R70302'},'CPU on antistatic bag; actual 1600X differs from query 1600')
a('150-i01','R5-2600','盒裝','unsupportedCpu',{'model':'AMD Ryzen 5 2600','opn':'YD2600BBM6IAF','serial':'4349110M90170','serialCertain':False},'Actual box window CPU top label visible; tiny serial uncertain')
a('152-i01','R5-2600','散片','unsupportedCpu',{'model':'AMD Ryzen 5 2600','opn':'YD2600BBM6IAF','serial':'4349454M90055'},'Physical CPU macro showing complete 2600 model')
a('157-i03','R7-2700X','盒裝','unsupportedCpu',{'model':'AMD Ryzen 7 2700X','serial':'9HI1961W80429'},'Physical creased box sticker shows full 2700X; serial I/1 uncertain')
a('102-i04','R9-7900X','散片','notLegibleSupportedCpu',{},'CPU backside; no model on this photo; supported model context in same gallery')
a('107-i02','R5-5600X','散片','notLegibleSupportedCpu',{},'CPU underside through clamshell; model context only from same public listing')
rows=c.read(c.RUN/'review-snapshot02d.json')
rejects={r['id']:'Reviewed contact sheet: quota reserve, extra same-listing view, covered CPU/whole system, non-CPU quota full, or no complete photo-level SKU' for r in rows if r['id'] not in choices}
rejects['h6b02-117-i01']='Rendered catalog box, not real object photograph'
rejects['h6b02-123-i01']='Intel logo illustration, not CPU photograph'
rejects['h6b02-124-i01']='Digital text overlay'
rejects['h6b02-149-i01']='Catalog render/composite, not physical photograph'
for k in ['112-i03','112-i04','135-i01','135-i02','142-i02','142-i03']:rejects['h6b02-'+k]='Photographed screen or benchmark screenshot'
h.annotate('02d',choices,rejects)
