from review_helpers6 import annotate
C={
 'h6b02-008-i02':('i9-12900K','盒裝','main',{'model':'i9-12900K','sSpec':'SRL4H','fpo':'V135I155','serial':'81BC759400586'},'Retail box label, gloss near barcode; SKU and batch readable'),
 'h6b02-011-i01':('R7-7700','散片','main',{'model':'AMD Ryzen 7 7700','opn':'100-000000592','batch':'2545PGK','serial':'9MU7926W50210'},'CPU on neutral light background'),
 'h6b02-011-i02':('R7-7700','散片','notLegibleSupportedCpu',{'serial':'9MU7926W50210'},'Same CPU contact side, no model visible'),
 'h6b02-012-i01':('R7-7700X','散片','main',{'model':'AMD Ryzen 7 7700X','opn':'100-000000591','batch':'2226PGY','serial':'9KN1087S20054'},'CPU on dark gray felt; actual suffix X, not query 7700'),
 'h6b02-014-i03':('R7-7700','散片','main',{'model':'AMD Ryzen 7 7700','opn':'100-000000592','batch':'2522SUK','serial':'9AMR008R50271'},'CPU on open hand'),
 'h6b02-014-i04':('R7-7700','散片','notLegibleSupportedCpu',{'serial':'9AMR008R50271'},'Contact side on same hand, model not visible'),
 'h6b02-017-i01':('i5-14400F','散片','main',{'model':'i5-14400F','sSpec':'SRN47','fpo':'X447K155'},'CPU on black foam, yellow cast and faint laser marking',True,'Full F suffix can be read manually, but low contrast makes this borderline; exclude from core score'),
 'h6b02-021-i01':('R5-7500F','散片','main',{'model':'AMD Ryzen 5 7500F','opn':'100-000000597','batch':'2443PGE','serial':'9MJ4672W40023'},'Close-up CPU on black foam'),
 'h6b02-022-i01':('R5-7500F','散片','main',{'model':'AMD Ryzen 5 7500F','opn':'100-000000597','batch':'2452SUK','serial':'9AKM546M50221'},'CPU in clear clamshell over light wood'),
 'h6b02-022-i02':('R5-7500F','散片','notLegibleSupportedCpu',{'serial':'9AKM546M50221'},'Same CPU backside through clamshell'),
 'h6b02-030-i01':('R7-4750G-PRO','散片','main',{'model':'AMD Ryzen 7 PRO 4750G','opn':'100-000000145','batch':'2127SUS','serialUncertain':'9JN0122M10358'},'CPU in plastic over wood, focus is soft',True,'Full PRO 4750G appears readable but last model character and serial soft; Claude must review separately'),
 'h6b02-031-i01':('R7-4750G-PRO','散片','main',{'model':'AMD Ryzen 7 PRO 4750G','opn':'100-000000145','batch':'2044PGS','serialUncertain':'9KR517W0082'},'CPU in clear plastic, wood background; serial not confidently complete'),
}
for k,n in {
 'h6b02-002-i03':'Closed laptop on desk, physical photograph',
 'h6b02-003-i03':'Small computer case interior, graphics card and cooling fan visible, CPU covered',
 'h6b02-005-i01':'Desktop case interior with covered CPU, physical photograph',
 'h6b02-006-i03':'Packaged physical RAM modules',
 'h6b02-024-i01':'Three physical smartphones on plain desk',
 'h6b02-025-i02':'Smartphone rear on wood desk',
 'h6b02-028-i04':'Closed HP laptop on textured fabric',
}.items():C[k]=('nonCpu','nonCpu','nonCpu',{},n)
annotate('02a',C,{
 'h6b02-006-i01':'Digital red arrow overlay on board photograph; excluded',
 'h6b02-006-i04':'CPU-Z screenshot, excluded',
 'h6b02-007-i01':'Embedded gallery UI/screenshot-like asset; excluded',
 'h6b02-007-i02':'Product diagram and callout text, excluded',
 'h6b02-007-i03':'Embedded gallery UI, excluded',
 'h6b02-007-i04':'Embedded gallery UI, excluded',
 'h6b02-026-i01':'Catalog rendering/composite, not a natural physical photo',
 'h6b02-026-i02':'Catalog rendering/composite, not a natural physical photo',
 'h6b02-026-i03':'Catalog rendering/composite, not a natural physical photo',
 'h6b02-026-i04':'Catalog rendering/composite, not a natural physical photo',
 'h6b02-032-i01':'Phone screenshot of listing gallery, excluded',
 'h6b02-032-i02':'Phone screenshot of listing gallery, excluded',
 'h6b02-032-i03':'Phone screenshot of listing gallery, excluded',
})
