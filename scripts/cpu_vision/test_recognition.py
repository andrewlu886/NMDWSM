import unittest
import numpy as np
import torch
from PIL import Image
from common import text_matches, decide, Recognizer, label_regions


class RecognitionTests(unittest.TestCase):
    def test_far_box_logo_supplies_only_actual_brand_context_not_missing_sku_digits(self):
        recognizer=self.guided_recognizer('15-12400F')
        logo=([[10,10],[120,10],[120,35],[10,35]],'Intel Core',.99)
        sku=([[300,250],[450,250],[450,280],[300,280]],'15-12400F',.96)
        recognizer.reader.readtext=lambda image,**kwargs:[logo,sku]
        result=recognizer.recognize(Image.new('RGB',(600,400)))
        self.assertTrue(result['accepted'])
        self.assertEqual(result['model'],'i5-12400F')
        self.assertIn(0,result['regions'][0]['contextReadingIndexes'])
        recognizer.reader.readtext=lambda image,**kwargs:[logo,(sku[0],'12400F',.99)]
        self.assertFalse(recognizer.recognize(Image.new('RGB',(600,400)))['accepted'])

    def test_mixed_box_and_cpu_regions_stay_separate_and_select_the_clearer_label(self):
        def line(text,x,y,width,height,score=.99):
            return ([[x,y],[x+width,y],[x+width,y+height],[x,y+height]],text,score)
        readings=[line('Intel Core i5-12400F',20,20,210,30),line('Intel Core i5-12400F',400,250,110,15)]
        regions=label_regions(readings,['i5-12400','i5-12400F'],(600,400))
        self.assertEqual(len(regions),2)
        self.assertLess(regions[0]['rect'][2],regions[1]['rect'][0])
        recognizer=self.guided_recognizer('unused')
        recognizer.reader.readtext=lambda image,**kwargs: readings
        result=recognizer.recognize(Image.new('RGB',(600,400)))
        self.assertTrue(result['accepted'])
        self.assertEqual(result['selectedRegionId'],'label-0')
        self.assertEqual(result['regionPolicy'],'clearest_complete_label')
        readings[1]=line('Intel Core i5-12400',400,250,110,15)
        conflict=recognizer.recognize(Image.new('RGB',(600,400)))
        self.assertFalse(conflict['accepted'])
        self.assertFalse(conflict['fusionEligible'])
        self.assertEqual(set(conflict['ocrModels']),{'i5-12400','i5-12400F'})

    def test_fusion_requires_a_complete_moderate_reading_and_existing_policy(self):
        policy={'topK':1,'ocrMinConfidence':.3,'enabled':True}
        for score in [.3,.59]:
            self.assertFalse(decide(np.array([1.]),['i5-12400F'],[('i5-12400F',score)],policy)['fusionEligible'])
        self.assertTrue(decide(np.array([1.]),['i5-12400F'],[('i5-12400F',.72)],policy)['fusionEligible'])
        self.assertFalse(decide(np.array([1.]),['i5-12400F'],[('i5-12400',.99)],policy)['fusionEligible'])
        policy['enabled']=False
        self.assertFalse(decide(np.array([1.]),['i5-12400F'],[('i5-12400F',.99)],policy)['fusionEligible'])

    def guided_recognizer(self, second_text):
        recognizer = Recognizer.__new__(Recognizer)
        recognizer.metadata = {'labels': ['i5-12400', 'i5-12400F'],
            'families': ['i5'], 'brands': ['Intel'], 'temperature': 1,
            'familyTemperature': 1, 'brandTemperature': 1,
            'policy': {'topK': 1, 'ocrMinConfidence': 0.6, 'enabled': True},
            'version': 'test', 'evaluation': {'test': {'fusion': {}}}}
        recognizer.net = lambda image: torch.zeros((1, 960))
        recognizer.head = lambda feature: torch.tensor([[0., 9.]])
        recognizer.family_head = recognizer.brand_head = lambda feature: torch.zeros((1, 1))
        class Reader:
            calls = 0
            def readtext(self, image, **kwargs):
                self.calls += 1
                return [([[20, 20], [100, 20], [100, 40], [20, 40]],
                         'Intel Core' if self.calls == 1 else second_text, 0.99)]
        recognizer.reader = Reader()
        return recognizer

    def test_gemma_hypothesis_triggers_pixel_based_recheck_not_a_forced_label(self):
        recognizer = self.guided_recognizer('Intel Core i5-12400F')
        result = recognizer.recognize(Image.new('RGB', (200, 100)), 'Category: CPU\nModel: i5-12400')
        self.assertEqual(recognizer.reader.calls, 2)
        self.assertTrue(result['guided']['focusedOcr'])
        self.assertEqual(result['guided']['hypothesis'], 'i5-12400')
        self.assertTrue(result['accepted'])
        self.assertEqual(result['model'], 'i5-12400F')

    def test_gemma_without_legible_pixels_cannot_make_cpu_accept(self):
        recognizer = self.guided_recognizer('unreadable')
        result = recognizer.recognize(Image.new('RGB', (200, 100)), 'Model: i5-12400F')
        self.assertFalse(result['accepted'])
        self.assertTrue(result['questions'])
        recognizer = self.guided_recognizer('Intel Core i5-12400F')
        result = recognizer.recognize(Image.new('RGB', (200, 100)))
        self.assertEqual(recognizer.reader.calls, 1)
        self.assertFalse(result['guided']['receivedGemma'])

    def test_small_text_retry_only_runs_after_an_abstention_on_small_label_text(self):
        def recognizer_for(threshold):
            recognizer = self.guided_recognizer('unused')
            recognizer.metadata['policy']['smallTextRetryBelowPx'] = threshold
            class Reader:
                calls = 0
                def readtext(self, image, **kwargs):
                    # Only a large upscale of the 20px label line resolves the full model.
                    self.calls += 1
                    text = 'Intel Core i5-12400F' if image.shape[1] >= 600 else 'Intel Core i5-1240'
                    return [([[20, 20], [100, 20], [100, 40], [20, 40]], text, 0.99)]
            recognizer.reader = Reader()
            return recognizer
        recognizer = recognizer_for(25)
        result = recognizer.recognize(Image.new('RGB', (200, 100)))
        self.assertTrue(result['accepted'])
        self.assertEqual(result['model'], 'i5-12400F')
        self.assertTrue(result['smallTextRetry'])
        self.assertNotIn('focusedOcrMaxScale', recognizer.metadata['policy'])
        recognizer = recognizer_for(15)
        self.assertFalse(recognizer.recognize(Image.new('RGB', (200, 100)))['accepted'])
        recognizer = recognizer_for(None)
        self.assertFalse(recognizer.recognize(Image.new('RGB', (200, 100)))['accepted'])

    def test_box_rotation_retry_is_gated_and_capped(self):
        def recognizer_for(**policy):
            recognizer = self.guided_recognizer('unused')
            recognizer.metadata['policy'].update(rotationRetry='boxes', rotationRetryGate=True, **policy)
            class Reader:
                def readtext(self, image, **kwargs):
                    # Sideways label: only reading each box turned resolves the model.
                    turned = bool(kwargs.get('rotation_info'))
                    text, score = ('Intel Core i5-12400F', 0.99) if turned else ('lntel Cnre', 0.4)
                    return [([[20, 10], [40, 10], [40, 90], [20, 90]], text, score)]
            recognizer.reader = Reader()
            return recognizer
        result = recognizer_for().recognize(Image.new('RGB', (200, 100)), 'Category: CPU\nModel: unknown')
        self.assertTrue(result['accepted'])
        self.assertEqual(result['model'], 'i5-12400F')
        # No Gemma CPU observation, or a photo over the text-box cap, keeps the abstention.
        self.assertFalse(recognizer_for().recognize(Image.new('RGB', (200, 100)))['accepted'])
        self.assertFalse(recognizer_for(rotationRetryMaxBoxes=0).recognize(Image.new('RGB', (200, 100)), 'Category: CPU')['accepted'])

    def test_direct_answers_require_clear_ocr_and_preserve_physical_coordinates(self):
        policy = {'topK': 1, 'ocrMinConfidence': 0.3, 'enabled': True}
        for score in [0.3, 0.6, 0.84]:
            self.assertFalse(decide(np.array([1.]), ['i5-12400F'], [('i5-12400F', score)], policy)['textVerified'])
        self.assertTrue(decide(np.array([1.]), ['i5-12400F'], [('i5-12400F', .99)], policy)['textVerified'])
        recognizer = self.guided_recognizer('Intel Core i5-12400F')
        result = recognizer.recognize(Image.new('RGB', (200, 100)), 'Model: i5-12400F')
        self.assertEqual(result['readings'][0]['box'], [[20.,20.],[100.,20.],[100.,40.],[20.,40.]])
        self.assertEqual(result['readings'][1]['coordinateSpace'], 'deskewed-upload-crop')
        self.assertIn('cropInResizedUpload', result['readings'][1])
        self.assertEqual(result['readings'][1]['preprocessing'], 'grayscale_contrast_2')

    def test_intel_suffix_is_not_lost(self):
        labels = ['i5-12400', 'i5-12400F', 'i5-12600K', 'i5-12600KF']
        self.assertEqual(text_matches([('Intel Core i5-12400F', 0.99)], labels)[0], ['i5-12400F'])
        self.assertEqual(text_matches([('i5 12600 K F', 0.99)], labels)[0], ['i5-12600KF'])
        self.assertEqual(text_matches([('i5-12400F', 0.3)], labels)[0], [])
        self.assertEqual(text_matches([('i5-12400', 0.99), ('F', 0.3)], labels)[0], [])
        self.assertEqual(text_matches([('Intel Core 15-12400F', 0.99)], labels)[0], ['i5-12400F'])
        self.assertEqual(text_matches([('Intel Core i5-124OOF', 0.99)], labels)[0], [])

    def test_amd_variants_need_vendor_and_complete_text(self):
        labels = ['R5-5600', 'R5-5600X', 'R5-5600XT', 'R7-5800X3D']
        self.assertEqual(text_matches([('AMD Ryzen 5 5600XT', 0.99)], labels)[0], ['R5-5600XT'])
        self.assertEqual(text_matches([('AMD Ryzen 7 5800X3D', 0.99)], labels)[0], ['R7-5800X3D'])
        self.assertEqual(text_matches([('price 5600', 0.99)], labels)[0], [])
        self.assertEqual(text_matches([('AMD Radeon RX 5600XT', 0.99)], labels)[0], [])

    def test_ultra_plus_and_conflicts(self):
        labels = ['Ultra 5 245K', 'Ultra 5 245KF', 'Ultra 5 250K Plus']
        self.assertEqual(text_matches([('Core Ultra 5 245KF', 0.99)], labels)[0], ['Ultra 5 245KF'])
        self.assertEqual(text_matches([('Ultra 5 250K', 0.99)], labels)[0], [])
        self.assertEqual(text_matches([('Core Ultra 5 250K Plus', .99)], labels)[0], ['Ultra 5 250K Plus'])
        self.assertEqual(text_matches([('AMD Ryzen 3 PRO 4350G', .99)], ['R3-4350G','R3-4350G-PRO'])[0], ['R3-4350G-PRO'])

    def test_visual_score_alone_cannot_confirm_identity(self):
        policy = {'topK': 1, 'ocrMinConfidence': 0.6, 'enabled': True}
        labels = ['i5-12400', 'i5-12400F']
        self.assertFalse(decide(np.array([0.999, 0.001]), labels, [], policy)['accepted'])
        self.assertFalse(decide(np.array([0.999, 0.001]), labels, [('i5-12400F', 0.99)], policy)['accepted'])
        self.assertTrue(decide(np.array([0.001, 0.999]), labels, [('i5-12400F', 0.99)], policy)['accepted'])
        policy['enabled'] = False
        self.assertFalse(decide(np.array([0.001, 0.999]), labels, [('i5-12400F', 0.99)], policy)['accepted'])

    def test_trained_family_can_corroborate_complete_text(self):
        policy = {'topK': 1, 'ocrMinConfidence': 0.75, 'enabled': True,
                  'allowFamily': True, 'familyMinProbability': 0.5}
        labels = ['i3-12100', 'i5-12400F']
        result = decide(np.array([0.7, 0.3]), labels, [('i5-12400F', 0.95)], policy, {'i3': 0.1, 'i5': 0.9})
        self.assertTrue(result['accepted'])
        self.assertFalse(decide(np.array([0.7, 0.3]), labels, [('i5-12400F', 0.95)], policy, {'i3': 0.9, 'i5': 0.1})['accepted'])

    def test_brand_guard_still_requires_an_exact_readable_sku(self):
        policy = {'topK': 1, 'ocrMinConfidence': 0.6, 'enabled': True,
                  'allowBrand': True, 'brandMinProbability': 0.7}
        labels = ['i5-12400F', 'R5-5600X']
        scores = np.array([0.1, 0.9])
        self.assertTrue(decide(scores, labels, [('Intel Core i5-12400F', 0.99)], policy,
                               brand_probabilities={'Intel': 0.95, 'AMD': 0.05})['accepted'])
        self.assertFalse(decide(scores, labels, [('Intel Core i5-12400F', 0.99)], policy,
                                brand_probabilities={'Intel': 0.05, 'AMD': 0.95})['accepted'])
        self.assertFalse(decide(scores, labels, [('Intel Core i5-12400', 0.99)], policy,
                                brand_probabilities={'Intel': 0.95, 'AMD': 0.05})['accepted'])

    def test_official_code_table_accepts_matching_code_and_rejects_conflicting_code(self):
        def line(text,score):
            return ([[20,20],[220,20],[220,50],[20,50]],text,score)
        recognizer=self.guided_recognizer('unused')
        recognizer.official={'SRL4W':'i5-12400F','SRL5Y':'i5-12400'}
        recognizer.reader.readtext=lambda image,**kwargs:[line('Intel Core i5-12400F',.7),line('SRL4W',.9)]
        result=recognizer.recognize(Image.new('RGB',(400,200)))
        self.assertTrue(result['accepted'])
        self.assertTrue(result['textVerified'])
        self.assertEqual(result['model'],'i5-12400F')
        recognizer.reader.readtext=lambda image,**kwargs:[line('Intel Core i5-12400F',.95),line('SRL5Y',.95)]
        result=recognizer.recognize(Image.new('RGB',(400,200)))
        self.assertFalse(result['accepted'])
        self.assertEqual(result['reason'],'model_text_vs_code_conflict')

    def test_confident_code_answers_when_weak_model_reads_agree(self):
        import text_v3
        policy={'topK':1,'ocrMinConfidence':0.6,'enabled':True,'allowBrand':True,'brandMinProbability':0.7}
        labels=['i9-14900KF','R5-5600X','R7-5800X']
        table={'SRN49':'i9-14900KF','100-000000065':'R5-5600X'}
        scores=np.array([0.2,0.4,0.4])
        intel={'Intel':0.9,'AMD':0.1}
        result=text_v3.decide_v3(scores,labels,[('i9-14900kF',0.3),('SRN49',0.95)],policy,table,brand_probabilities=intel)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['label'],'i9-14900KF')
        amd={'Intel':0.1,'AMD':0.9}
        result=text_v3.decide_v3(scores,labels,[('AMD Ryzen 5 5800X',0.2),('100-000000065',0.9)],policy,table,brand_probabilities=amd)
        self.assertFalse(result['accepted'])
        self.assertEqual(result['reason'],'low_confidence_suffix')
        result=text_v3.decide_v3(scores,labels,[('AMD Ryzen 5 5600X',0.3)],policy,table,brand_probabilities=amd)
        self.assertFalse(result['accepted'])

    def test_gemma_reading_the_same_model_replaces_a_disagreeing_classifier(self):
        import text_v3
        policy={'topK':1,'ocrMinConfidence':0.3,'enabled':True,'ruleBMinConfidence':0.5,'gemmaCorroborates':True}
        labels=['i5-12400F','i5-12400','R5-5600X']
        scores=np.array([0.05,0.05,0.9])
        decide=lambda lines,gemma: text_v3.decide_v3(scores,labels,lines,policy,{},gemma_model=gemma)
        self.assertEqual(decide([('i5-12400F',0.55)],'i5-12400F')['label'],'i5-12400F')
        # Gemma alone, a different Gemma model, a read below the threshold or a weaker rival suffix never answers.
        self.assertFalse(decide([],'i5-12400F')['accepted'])
        self.assertFalse(decide([('i5-12400F',0.55)],'R5-5600X')['accepted'])
        self.assertFalse(decide([('i5-12400F',0.45)],'i5-12400F')['accepted'])
        self.assertFalse(decide([('i5-12400F',0.55),('i5-12400',0.2)],'i5-12400F')['accepted'])
        self.assertFalse(text_v3.decide_v3(scores,labels,[('i5-12400F',0.55)],dict(policy,gemmaCorroborates=False),{},gemma_model='i5-12400F')['accepted'])

    def test_confident_code_line_is_its_own_label_region(self):
        def line(text,score,y=20):
            return ([[20,y],[220,y],[220,y+30],[20,y+30]],text,score)
        recognizer=self.guided_recognizer('unused')
        recognizer.official={'SRL4W':'i5-12400F','SRL5Y':'i5-12400'}
        # Only the full-image pass sees the code line; the focused crop re-reads the weak model line alone.
        def reads(code_score):
            calls=[]
            def readtext(image,**kwargs):
                calls.append(1)
                return [line('i5-12400F',.3)]+([line('SRL4W',code_score,80)] if len(calls)==1 else [])
            return readtext
        recognizer.reader.readtext=reads(.95)
        result=recognizer.recognize(Image.new('RGB',(400,200)))
        self.assertTrue(result['accepted'])
        self.assertEqual(result['model'],'i5-12400F')
        self.assertEqual(result['selectedRegionId'],'code-0')
        recognizer.reader.readtext=reads(.5)
        self.assertFalse(recognizer.recognize(Image.new('RGB',(400,200)))['accepted'])

    def test_amd_opn_allows_one_gap_but_never_borrows_digits(self):
        import text_v3
        table={'100-000000263':'R7-5700G','100-000000252':'R5-5600G','100-000000065':'R5-5600X'}
        self.assertEqual(text_v3.read_codes([('100-0000002 63',0.9)],table,0.6),{'100-000000263':'R7-5700G'})
        self.assertEqual(text_v3.read_codes([('100-000000065 2213PGS',0.9)],table,0.6),{'100-000000065':'R5-5600X'})
        self.assertEqual(text_v3.read_codes([('100-00000025 2136',0.9)],table,0.6),{})

    def test_fixed_ocr_confusions_still_spell_a_complete_real_model(self):
        labels=['R7-5800X','R7-5800X3D','R5-3400G','R5-5600','R5-5600G','R5-5600GT','i5-12400','i5-12400F',
                'Ultra 5 225','Ultra 5 225F','Ultra 7 265K','Ultra 7 265KF','Ultra 7 270K Plus']
        read=lambda *texts: text_matches([(text,.9) for text in texts],labels)[0]
        self.assertEqual(read('AMD Ryzen 7 5800X30'),['R7-5800X3D'])
        self.assertEqual(read('AMD Ryzen 7 5800XJD'),['R7-5800X3D'])
        self.assertEqual(read('AMD Ryzen 7 5800X'),['R7-5800X'])
        self.assertEqual(read('5800X30'),[])  # AMD context is still required
        self.assertEqual(read('AMD Ryzen 5 34006'),['R5-3400G'])
        self.assertEqual(read('AMD Ryzen 5 56006T'),['R5-5600GT'])
        self.assertEqual(read('AMD Ryzen 5 5600 6-Core Processor'),['R5-5600'])
        self.assertEqual(read('15-12400F','X228L650'),['i5-12400F'])
        self.assertEqual(read('{5-12400F','Intel Core'),['i5-12400F'])
        self.assertEqual(read('15-12400F'),[])  # no Intel context
        self.assertEqual(read('265KF','LGA1851'),['Ultra 7 265KF'])
        self.assertEqual(read('270K Plus','LGA1851'),['Ultra 7 270K Plus'])
        self.assertEqual(read('225F','X517L121'),['Ultra 5 225F'])
        self.assertEqual(read('265K'),[])  # no Ultra context
        self.assertEqual(read('225','LGA1851'),[])  # a bare suffix-less number needs the word ULTRA
        self.assertEqual(read('INTEL CORE ULTRA 5','225'),['Ultra 5 225'])
        # A corrected suffix must end the reading: '?' is an unread character (here the 2 of 9950X3D2).
        self.assertEqual(text_matches([('AMD Ryzen 9 9950XJD?',.9)],['R9-9950X3D','R9-9950X3D2'])[0],[])
        self.assertEqual(read('265KF?','LGA1851'),[])


if __name__ == '__main__':
    unittest.main()
