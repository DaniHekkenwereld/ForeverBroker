"""Read-only conversion research. Copper per input unit, not realized P&L.

Community model: https://www.curseforge.com/wow/addons/salvagecalc
Cross-check: https://www.wow-professions.com/forever/disenchanting-guide
Item levels are TK 'lvl', NOT required levels. Uncommon only for now.
Source disagreements and unverified salvager costs forbid automatic purchases.
"""
import math
from fractions import Fraction

# max ilvl, dust ID, average dust, essence ID, average essence, shard ID
BRACKETS = (
    (15,10940,1.5,10938,1.5,None),
    (20,10940,2.5,10939,1.5,10978),
    (25,10940,5,10998,1.5,10978),
    (30,11083,1.5,11082,1.5,11084),
    (35,11083,3.5,11134,1.5,11138),
    (40,11137,1.5,11135,1.5,11139),
    (45,11137,3.5,11174,1.5,11177),
    (50,11176,1.5,11175,1.5,11178),
    (55,11176,3.5,16202,1.5,14343),
    (60,16204,1.5,16203,1.5,14344),
    (65,16204,3.5,16203,2,14344),
)
# Top-tier essence yield deliberately conservative (sources disagree).
ESSENCES=((10938,10939),(10998,11082),(11134,11135),(11174,11175),(16202,16203))
PAIR={i:(l,g) for l,g in ESSENCES for i in (l,g)}

def positive(v):
    return type(v) is int and 0<v<=100_000_000_000

def reference(market,item,clock):
    row=market.get(item) or {}
    ask=row.get('ask'); sale=row.get('lastSoldP'); at=row.get('lastSoldT')
    vol=row.get('vol24')
    if not positive(ask):return None
    if (positive(sale) and type(at) is int and 0<=clock-at//1000<=86400
            and type(vol) is int and vol>0):
        return min(ask,sale),True
    return ask,False

def analyze(market,market_t,clock,cfg):
    """Return every profitable modeled candidate; no top-N item cutoff."""
    fresh=0<=clock-market_t<=5400
    cut=Fraction(str(cfg.get('cut_pct',5)))/100
    if not 0<=cut<1:raise ValueError('Invalid AH cut')
    roi=Fraction(str(cfg.get('min_roi_pct',15)))/100
    if roi<0:raise ValueError('Invalid ROI')
    extra_cost=cfg.get('arbitrage_cost_per_input_copper')
    cost_known=type(extra_cost) is int and extra_cost>=0
    extra_cost=extra_cost if cost_known else 0
    bonus=cfg.get('arbitrage_salvager_bonus') is True and cost_known
    candidates=[]; unknown_metadata=0; evaluated=0; missing_materials=0
    def output_value(item):
        direct=reference(market,item,clock)
        options=[]
        if direct:options.append((Fraction(direct[0]),direct[1],item,1))
        if item in PAIR:
            l,g=PAIR[item]
            other= g if item==l else l
            converted=reference(market,other,clock)
            if converted:
                ratio=Fraction(1,3) if item==l else Fraction(3)
                # Fractional combine only describes an aggregate batch.
                options.append((converted[0]*ratio,converted[1],other,ratio))
        # Prefer a priced exit supported by recent reported sales, then value.
        return max(options,key=lambda x:(x[1],x[0])) if options else None
    def add(item,kind,ask,input_qty,outputs,extra=0):
        nonlocal missing_materials,evaluated
        if not positive(ask):return
        evaluated+=1
        resolved=[]
        for oid,expected in outputs:
            p=output_value(oid) if kind=='DISENCHANT' else None
            if kind!='DISENCHANT':
                r=reference(market,oid,clock)
                if r:p=(Fraction(r[0]),r[1],oid,1)
            if p is None:
                missing_materials+=1;return
            resolved.append((oid,expected,p))
        gross=sum(Fraction(str(n))*p[0] for _,n,p in resolved)
        proceeds=math.floor(gross*(1-cut))
        spend=ask*input_qty+extra
        net=proceeds-spend
        max_buy=max(0,math.floor((Fraction(proceeds,1+roi)-extra)/input_qty))
        if net<=0:return
        all_sales=all(p[1] for _,_,p in resolved)
        rows=market.get(item) or {}
        candidates.append(dict(id=item,name=rows.get('name') or str(item),kind=kind,
            ask=ask,input_qty=input_qty,expected_gross=math.floor(gross),
            expected_net_before_unknown_costs=net,max_buy_before_unknown_costs=max_buy,
            roi_pct=round(net/spend*100,2),sale_indicators=all_sales,
            cost_assumption=extra,salvager_bonus=(bonus if kind=='DISENCHANT' else False),
            status=('VEROUDERD' if not fresh else 'VERIFIËREN' if all_sales and ask<=max_buy else 'ONDERZOEK'),
            outputs=[dict(id=oid,expected_qty=float(n),exit_id=p[2],exit_qty_per_output=float(p[3]),
                          reference_value_per_output=math.floor(p[0])) for oid,n,p in resolved]))
    for item,row in market.items():
        if not isinstance(row,dict) or row.get('cls') not in ('Armor','Weapon'):continue
        q=row.get('q'); lvl=row.get('lvl')
        if q is None or type(lvl) is not int or lvl<=0:
            unknown_metadata+=1;continue
        if q!='UNCOMMON' or lvl>65:continue
        # Explicitly exclude nonstandard gear classes if marked by provider.
        if row.get('sub') in ('Miscellaneous','Fishing Poles'):continue
        bracket=next(b for b in BRACKETS if lvl<=b[0])
        _,dust,da,ess,ea,shard=bracket
        armor=row['cls']=='Armor'
        pd,pe=(.75,.20) if armor else (.20,.75)
        if not shard:pd,pe=(.80,.20) if armor else (.20,.80)
        outputs=[(dust,pd*(da+(.5 if bonus else 0))),
                 (ess,pe*(ea+(.5 if bonus else 0)))]
        if shard:outputs.append((shard,.05))
        add(item,'DISENCHANT',row.get('ask'),1,outputs,extra_cost)
    for l,g in ESSENCES:
        add(g,'SPLIT_ESSENCE',(market.get(g) or {}).get('ask'),1,[(l,3)])
        add(l,'COMBINE_ESSENCE',(market.get(l) or {}).get('ask'),3,[(g,1)])
    candidates.sort(key=lambda r:(r['status']=='VERIFIËREN',r['expected_net_before_unknown_costs']),reverse=True)
    return dict(market_items=len(market),evaluated=evaluated,unknown_metadata=unknown_metadata,
                missing_materials=missing_materials,cost_known=cost_known,
                fresh=fresh,candidates=candidates,model='community estimates; manual verification; no guaranteed sales')
