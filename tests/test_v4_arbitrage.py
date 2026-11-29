import unittest

import v4_arbitrage
import legacy

NOW=1800000000

def price(ask,**kwargs):
    return dict(ask=ask,lastSoldP=ask,lastSoldT=NOW*1000,vol24=100,**kwargs)

class ArbitrageTests(unittest.TestCase):
    def test_weapon_vs_armor_and_no_top_twenty(self):
        market={16204:price(1000),16203:price(30000),14344:price(30000)}
        for i in range(200000,200060):
            market[i]=price(17500,cls='Weapon',q='UNCOMMON',lvl=56)
        market[300000]=price(17500,cls='Armor',q='UNCOMMON',lvl=56)
        report=v4_arbitrage.analyze(market,NOW,NOW,{})
        rows=report['candidates']
        self.assertEqual(len(rows),60)
        self.assertEqual(report['evaluated'],61)
        self.assertEqual(rows[0]['expected_gross'],35550)
        self.assertEqual(rows[0]['expected_net_before_unknown_costs'],16272)

    def test_split_and_combine_are_mutually_exclusive_at_same_prices(self):
        market={16202:price(13000),16203:price(30000)}
        rows=v4_arbitrage.analyze(market,NOW,NOW,{})['candidates']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['kind'],'SPLIT_ESSENCE')
        self.assertEqual(rows[0]['expected_net_before_unknown_costs'],7050)
        market={16202:price(5000),16203:price(30000)}
        row=v4_arbitrage.analyze(market,NOW,NOW,{})['candidates'][0]
        self.assertEqual(row['kind'],'COMBINE_ESSENCE')
        self.assertEqual(row['input_qty'],3)
        self.assertEqual(row['expected_net_before_unknown_costs'],13500)

    def test_missing_metadata_and_price_are_not_invented(self):
        market={1:price(100,cls='Weapon',lvl=56),2:price(100,cls='Weapon',q='UNCOMMON',lvl=56)}
        report=v4_arbitrage.analyze(market,NOW,NOW,{})
        self.assertEqual(report['unknown_metadata'],1)
        self.assertEqual(report['missing_materials'],1)
        self.assertEqual(report['candidates'],[])

    def test_stale_and_ask_only(self):
        market={16202:dict(ask=13000),16203:price(30000)}
        row=v4_arbitrage.analyze(market,NOW,NOW,{})['candidates'][0]
        self.assertEqual(row['status'],'ONDERZOEK')
        row=v4_arbitrage.analyze(market,NOW,NOW+6000,{})['candidates'][0]
        self.assertEqual(row['status'],'VEROUDERD')

    def test_bonus_not_assumed_without_explicit_cost(self):
        market={16204:price(1000),16203:price(30000),14344:price(30000),
                1:price(17500,cls='Weapon',q='UNCOMMON',lvl=56)}
        cfg={'arbitrage_salvager_bonus':True}
        base=v4_arbitrage.analyze(market,NOW,NOW,cfg)['candidates'][0]
        self.assertFalse(base['salvager_bonus'])
        cfg['arbitrage_cost_per_input_copper']=100
        bonus=v4_arbitrage.analyze(market,NOW,NOW,cfg)['candidates'][0]
        self.assertTrue(bonus['salvager_bonus'])
        self.assertGreater(bonus['expected_net_before_unknown_costs'],base['expected_net_before_unknown_costs'])
