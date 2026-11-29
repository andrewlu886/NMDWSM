import review_helpers6 as h
import collect6 as c
choices={}
def a(k,label,cat,s,reading,note):choices['h6b04-'+k]=(label,cat,s,reading,note)
a('001-i01','i7-14700KF','盒裝','main',{'model':'Intel Core i7-14700KF'},'Creased physical box on wood; full KF suffix clear')
a('003-i01','i9-13900K','盒裝','main',{'model':'Intel Core i9-13900K'},'Physical box on white desk with reflected room light; complete13900K visible')
a('008-i01','R7-9850X3D','盒裝','main',{'model':'AMD Ryzen 7 9850X3D'},'Physical black retail box, complete model on top sticker')
a('009-i01','i7-13700','盒裝','main',{'model':'Intel Core i7-13700'},'Box plus stock cooler against wall; entire13700 with no suffix visible')
a('014-i01','R5-3400G','散片','main',{'model':'AMD Ryzen 5 3400G'},'CPU in open clamshell on wood, pale full model still legible')
a('018-i01','R7-5700X','散片','main',{'model':'AMD Ryzen 7 5700X'},'CPU on folded paper, lightly printed complete model readable at original size')
a('019-i01','i9-13900KF','盒裝','main',{'model':'Intel Core i9-13900KF'},'Box and underside CPU on manual, entire box KF suffix clear')
a('022-i03','R7-5700','散片','main',{'model':'AMD Ryzen 7 5700','opn':'100-000000743','serial':'9NG2673M50252','serialCertain':False},'Clamshell CPU on dark desk; full5700 and no X suffix, serial tentative')
a('036-i01','i9-14900K','盒裝','main',{'model':'Intel Core i9-14900K'},'Physical box on wooden floor, naturally wide view with complete14900K visible')
a('030-i01','R5-3600X','散片','unsupportedCpu',{'model':'AMD Ryzen 5 3600X','opn':'100-000000022','serial':'9HW4072M00489'},'CPU on pale textured table; actualX suffix differs from acquisition hint3600')
a('031-i01','R5-3600X','散片','unsupportedCpu',{'model':'AMD Ryzen 5 3600X','opn':'100-000000022','serial':'9HP7687S90023','serialCertain':False},'CPU held in palm, complete3600X model; tiny serial uncertain')
a('032-i01','R5-3600X','散片','unsupportedCpu',{'model':'AMD Ryzen 5 3600X','opn':'100-000000022','serial':'9HP7908S90101'},'CPU on dark textured surface with warm glare; X remains legible')
a('040-i02','i9-9900K','散片','unsupportedCpu',{'model':'Intel Core i9-9900K','sspec':'SRG19','fpo':'L832F368'},'In socket sideways, full9900K legible; query285K is incorrect for image')
a('047-i01','R7-1800X','散片','unsupportedCpu',{'model':'AMD Ryzen 7 1800X','opn':'YD180XBCM88AE','serial':'9R6751S070D56','serialCertain':False},'Real CPU macro, full1800X visible; different from acquisition hint4350G')
rows=c.read(c.RUN/'review-snapshot04a.json')
rejects={r['id']:'Contact sheet reviewed: quota reserve, extra same-unit angle, whole computer/other hardware, or model not independently established' for r in rows if r['id'] not in choices}
rejects['h6b04-004-i01']='Physical press kit but exact box SKU is washed out; no complete model in photo'
rejects['h6b04-005-i01']='White-background stock-like CPU image with uncertain photographic authenticity; excluded conservatively'
rejects['h6b04-010-i01']='Logo/promotional illustration'
for k in ['021-i01','021-i02','021-i03','021-i04']:rejects['h6b04-'+k]='Digital timestamp and/or annotation overlay'
for k in ['026-i01','028-i03','034-i01','034-i02']:rejects['h6b04-'+k]='Screenshot rather than physical CPU photograph'
h.annotate('04a',choices,rejects)
