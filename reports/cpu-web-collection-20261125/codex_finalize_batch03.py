"""Record review decisions for newly staged originals without admitting data."""
import copy
from pathlib import Path
from codex_collect import OUT, read, save

audit=read(OUT/'codex-followup-fingerprints-v002.json')
rows=audit['rows']
chosen={
 '8998236c45':{'codexVerdict':'pass-pending-claude','entityGroup':'codex20261125:i9-12900KS:U234E0X401084',
     'groupingBasis':'box serial and FPO; distinct from the accepted X208M159 / oldgroup:533 extra view',
     'readings':{'model':'i9-12900KS','sSpec':'SRLDD','fpo':'X204P096','serialNumber':'U234E0X401084','productCode':'BX8071512900KS'},
     'qualityNotes':['Clean genuine outer-box label photo; exact model visible.',
                     'Same gallery includes bare CPU X204P096 and partial serial 01084, retained only as identity evidence.',
                     'Not the earlier accepted X208M159 box. No formal fingerprint or text-index hit; independentUnitVerified remains false pending cross-review.']},
 '9358f8b0ad':{'codexVerdict':'pass-pending-claude','entityGroup':'codex20261125:i9-13900KS:box:src-z722417586',
     'groupingBasis':'source-photo group; serial/FPO not used until independently read',
     'readings':{'model':'i9-13900KS','sSpec':'SRMBX','productCode':'BX8071513900KS','fpo':None,'serialNumber':None},
     'qualityNotes':['Clean genuine outer-box bottom label; exact model visible.',
                     'Another front image in this gallery has promotional overlay and is excluded; this selected label image has none.',
                     'Please independently read the small batch/serial; no unconfirmed serial is used as an entity key.']},
 '5fe3fba4c0':{'codexVerdict':'pass-pending-claude','entityGroup':'codex20261125:i9-12900:box:src-5fe3fba4c0',
     'groupingBasis':'source-photo group; no readable serial',
     'readings':{'model':'i9-12900','socket':'LGA1700','fpo':None,'serialNumber':None},
     'qualityNotes':['Genuine box photo with scuffs and physical shop price stickers.',
                     'Printed i9-12900 / LGA1700 is clear. No digital seller watermark or overlay.']},
 '2263f995f4':{'codexVerdict':'uncertain-catalog-photo-versus-render','entityGroup':'codex20261125:Ultra 5 250KF Plus:box:src-2263f995f4',
     'groupingBasis':'source artwork group; no serial and physical unit unverified',
     'readings':{'model':'Ultra 5 250KF Plus','socket':'LGA1851','fpo':None,'serialNumber':None},
     'qualityNotes':['Clean white-background catalog box image with CORE ULTRA 5 and 250KF Plus / LGA1851 visible.',
                     'Photograph-versus-render unresolved; do not describe as verified physical-box photograph.',
                     'ead95bea19 is the same underlying product artwork with different white margins; manually excluded despite no threshold hit.',
                     'Please decide whether this meets the updated outer-box rule; not counted as approved.']},
}
rejects={
 'ead95bea19':('reject-manual-duplicate','Same underlying catalog artwork as 2263f995f4; whitespace/resize evades strict thresholds.'),
 '6657fec1a8':('reject-model-not-visible','Generic i9/12th-gen box; exact i9-12900 is absent.'),
 'b5c01a0d9c':('reject-overlay','Large digitally added promotional text on the photo.'),
 '0e204697cb':('reject-redacted','CPU text deliberately painted out through rear window.'),
 '179b8eb0d8':('reject-redacted','Serial and batch deliberately painted out.'),
 '692b287534':('reject-model-not-visible','Only generic i9/13th-gen Special Edition exterior; exact model absent.'),
 '11adab07c1':('reject-model-not-visible','Only generic i9/13th-gen Special Edition exterior; exact model absent.'),
 'c85d729ea2':('reject-model-not-visible','Only generic i9/13th-gen Special Edition exterior; exact model absent.'),
 '590db34caf':('reject-overlay','Digitally added promotional banner; use the clean same-gallery label instead.'),
 'c9f3d42d15':('reject-model-not-visible','Side panel lacks the complete model.'),
 'b291ce8744':('reject-not-boxed','Bare CPU with digital model overlay, outside this boxed task.'),
 '8b929bc1e3':('reject-not-boxed','CPU underside, outside this boxed task.'),
 'ae93c9415c':('reject-not-product-photo','CPU-Z screenshot.'),
 '89f3915ea6':('reject-not-product-photo','Software screenshot.'),
 '5abea6bfd9':('reject-model-not-visible','Premium outer-box front shows Special Edition but no complete model; use label from same gallery.'),
 'f0eecfb88a':('identity-evidence-only','Bare CPU X204P096 supports same-gallery box identity; not a boxed candidate.'),
 '649a2f7db8':('identity-evidence-only','Partial CPU serial 01084 supports same-gallery identity; not a boxed candidate.'),
}
alternatives={
 '94fe86a0eb':'Clean exact-model front, but source is a general Shopee category, not the exact listing. Prefer the verified serial-bearing box.',
 '5e7d417997':'Clean exact-model front with public source evidence, but companion photos redact serial/batch; physical independence unknown. Prefer 8998236c45.',
 '1f3422dd58':'Clean closed-box window; model visible on the CPU through the window, not printed exterior. Alternative only; not counted.',
 '02802b1c87':'Same source/CPU as 1f3422dd58, FPO X322M165; alternative view, no extra group.',
 '04a1e917df':'Rear box/window same source as chosen 9358f8b0ad; exact model not printed in selected view, no extra group.',
 'a50915be67':'Rear box/window same source as chosen 9358f8b0ad; no extra group.',
}
selection=[]; batch=[]
for r in rows:
    h=r['sha256'][:10]
    item=copy.deepcopy(r)
    assert not item['codexDedup']['matches']
    item.update({'claudeVerdict':'pending','claudeReviewStatus':'pending','trainable':False,'split':None,
                 'independentUnitVerified':False,'countsAsNewGroup':False,'admissionExecuted':False})
    if h in chosen:
        item.update(chosen[h]); item['proposedNewGroup']=True
        batch.append(item)
    elif h in rejects:
        item.update({'codexVerdict':rejects[h][0],'qualityNotes':[rejects[h][1]]})
    else:
        assert h in alternatives,h
        item.update({'codexVerdict':'alternative-not-counted','qualityNotes':[alternatives[h]]})
    selection.append(item)
    save(Path(item['path']).parent.parent/('codex_pending_20261125_'+h+'-v002.json'),item)
batch.sort(key=lambda r:['i9-12900KS','i9-13900KS','i9-12900','Ultra 5 250KF Plus'].index(r['model']))
save(OUT/'codex-selection02.json',{'date':'2026-11-25','rows':selection,
     'stagedOriginals':len(rows),'submissionCandidates':len(batch),'codexPassCandidates':3,'uncertainCatalogCandidate':1,
     'manualDuplicates':[{'sha256Prefix':'ead95bea19','sameUnderlyingArtworkAs':'2263f995f4'}],
     'admissionExecuted':False,'trainingExecuted':False})
save(OUT/'codex-batch03.json',{'date':'2026-11-25','finder':'codex','ruleBasis':'Direct user request plus Bridge170-171 context; exact outer-box model visible',
     'rows':batch,'dedupAudit':str(OUT/'codex-followup-fingerprints-v002.json'),
     'formalReferences':1555,'pendingReferencesIncludingCandidates':141,
     'codexPassCandidates':3,'uncertainCatalogCandidate':1,
     'approvedNewGroupsInThisSubmission':0,'admissionExecuted':False,'trainingExecuted':False})
print('Saved 27 versioned decisions; batch03 = 3 pass candidates + 1 uncertain catalog candidate.')
