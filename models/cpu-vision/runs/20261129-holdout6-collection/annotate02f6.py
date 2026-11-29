import review_helpers6 as h
import collect6 as c
choices={}
def a(k,label,cat,s,reading,note,*extra):choices['h6b02-'+k]=(label,cat,s,reading,note,*extra)
a('214-i02','i5-14500','散片','main',{'model':'Intel Core i5-14500','sspec':'SRN3T','fpo':'X516L720'},'Sideways physical CPU on protective bag, complete model clear')
a('216-i01','Ultra 7 270K Plus','盒裝','main',{'model':'Intel Core Ultra 7 270K Plus'},'Physical dark box with glare and normal surface wear; entire Plus suffix visible')
a('218-i01','i9-13900KS','散片','main',{'model':'Intel Core i9-13900KS','sspec':'SRMBX','fpo':'X246K051'},'Loose physical CPU on cardboard, full KS suffix readable')
a('229-i01','R5-8400F','散片','main',{'model':'AMD Ryzen 5 8400F','opn':'100-000001591','serial':'9ADB469P40196','serialCertain':False},'Physical CPU on black foam; actual8400F differs from query7700, tiny serial uncertain')
a('237-i01','i5-12600K','盒裝','main',{'model':'Intel Core i5-12600K'},'Physical blue box, complete printed12600K; query12600 was only acquisition hint')
a('239-i01','R9-9900X3D','散片','main',{'model':'AMD Ryzen 9 9900X3D','opn':'100-000001368'},'CPU through hand-held clamshell under dim room light; full9900X3D visible, serial not certified')
a('240-i01','i3-13100T','散片','unsupportedCpu',{'model':'Intel Core i3-13100T','sspec':'SRMBT','fpo':'X339P436'},'Physical CPU on gray desk; actualT suffix differs from query13100; T SKU not in supported labels')
a('232-i03','i3-12100T','散片','unsupportedCpu',{'model':'Intel Core i3-12100T','sspec':'SRL64','fpo':'X231E704'},'CPU in socket, actualT suffix differs from query12100; soft focus deserves borderline review',True,'Soft focus; complete12100T and SRL64 can be read but should be scored separately')
rows=c.read(c.RUN/'review-snapshot02f.json')
rejects={r['id']:'Contact sheet reviewed; whole computer/other object, spare view, quota reserve, or full photo-level SKU not established' for r in rows if r['id'] not in choices}
rejects['h6b02-216-i03']='Digital redaction over CPU serial/code'
for k in ['210-i02','211-i02','232-i02']:rejects['h6b02-'+k]='Cartoon or logo illustration, not a physical photograph'
for k in ['218-i03','218-i04','240-i03','240-i04']:rejects['h6b02-'+k]='Screen capture/photographed benchmark screen'
h.annotate('02f',choices,rejects)
