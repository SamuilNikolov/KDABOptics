from unittest import TestCase

from .recipe_repeat import RECIPES,TRAIN,paired,check_recipe


class RecipeTests(TestCase):
    def test_rates_weight_each_training_equally(self):
        before = {1:(1,10),2:(1,100),3:(3,4)}
        after = {2:(1,100),1:(3,10),3:(2,4)}
        self.assertEqual(paired(before,after),dict(mean_pp=-1.6667,median_pp=0.,min_pp=-25.,
                                                  max_pp=20.,increased=1,tied=1,decreased=1))

    def test_reject_changed_denominator_or_missing_training(self):
        before = {1:(1,10),2:(2,10)}
        for invalid in ({1:(1,10)},{1:(1,10),3:(2,10)},{1:(1,9),2:(1,10)},{1:(1,10),2:(11,10)}):
            with self.assertRaises(ValueError):
                paired(before,invalid)

    def test_shared_mask_and_fixed_inputs(self):
        meta = {name:dict(seed=811,segment='same',groups=list(TRAIN),mask_seed=2703,version=1,
                          epochs=20,plain=p,consistency=c,twin_weight=w,width=b,cache=str(p))
                for name,(p,c,w,b) in RECIPES.items()}
        check_recipe(meta,811,'same')
        for field,value in [('seed',812),('segment','other'),('groups',[]),('consistency',1.5),
                            ('cache','another'),('width',1),('hard_fraction',.2)]:
            with self.assertRaises(ValueError):
                check_recipe(dict(meta,Wide=dict(meta['Wide'],**{field:value})),811,'same')
