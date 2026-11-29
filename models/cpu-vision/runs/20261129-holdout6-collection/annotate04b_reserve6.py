import collect6 as c
lookup={r['id']:r for r in c.read(c.RUN/'review-snapshot04b.json')}
out=[]
for i,label,cat,rd,note in [
 ('h6b04-073-i02','R9-7900X','盒裝',{'model':'AMD Ryzen 9 7900X'},'Physical package on yellow fabric; actual7900X differs from query7900'),
 ('h6b04-105-i01','R7-5800X3D','散片',{'model':'AMD Ryzen 7 5800X3D','opn':'100-000000651'},'Physical CPU against dark red lighting, complete5800X3D readable; small serial not certified'),
]:
 r={**lookup[i],'label':label,'visualLabel':label,'category':cat,'reading':rd,'stratum':'main','legibility':'legible','evaluationBucket':'main-core','humanReviewed':True,'nativeInspected':True,'reviewBorderline':False,'reviewBorderlineReason':None,'status':'eligible-pending-identity-and-caps','note':note,'unitGroup':'h6:listing:'+c.hashlib.sha256(c.key(lookup[i]['sourceUrl']).encode()).hexdigest()[:16]};out.append(r)
c.save(c.RUN/'human-review-zz-reserves.json',out)
