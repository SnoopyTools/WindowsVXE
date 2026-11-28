from autolayout import preview

SOURCE='''<document><objects><view id="root"><rect key="frame" width="100" height="100"/><subviews><view id="p"><rect key="frame" x="10" y="5" width="50" height="50"/><edgeInsets key="layoutMargins" top="3" left="7" bottom="4" right="9"/><viewLayoutGuide key="layoutMargins" id="m"/><subviews><label id="a"><rect key="frame" x="1" y="2" width="10" height="12"/></label></subviews></view><label id="b"><rect key="frame" x="70" y="20" width="15" height="12"/></label></subviews><constraints>{}</constraints></view></objects></document>'''
def c(a,attr,b,attr2,constant=0,extra=''):
    return f'<constraint firstItem="{a}" firstAttribute="{attr}" secondItem="{b}" secondAttribute="{attr2}" constant="{constant}" {extra}/>'
def test_cross_branch():
    s=SOURCE.format(c('p','leading','root','leading',10)+c('b','leading','root','leading',70)+c('a','trailing','b','leading',-5))
    r,w=preview(s,0,100,100)
    assert r.children[0].children[0].frame[0]==45
    assert not any('unsupported' in x for x in w)
def test_nested_margin_guide():
    s=SOURCE.format(c('p','leading','root','leading',10)+c('a','leading','m','leading')+c('a','trailing','m','trailing')+c('p','width','root','width',-50))
    r,w=preview(s,0,100,100)
    assert r.children[0].children[0].frame==(7,2,34,12)
def test_margin_attribute():
    r,w=preview(SOURCE.format(c('a','leading','p','leadingMargin')),0,100,100)
    p=r.children[0];assert p.children[0].frame[0]==7

def test_conflict_preserves_frames():
    r,w=preview(SOURCE.format(c('a','leading','b','leading')+c('a','leading','b','leading',1)),0,100,100)
    assert r.children[0].children[0].frame==(1,2,10,12)
    assert any('conflicting' in x for x in w)
def test_unknown_margins_reported():
    s=SOURCE.format(c('a','leading','p','leadingMargin')).replace('key="layoutMargins" top="3"','key="other" top="3"')
    r,w=preview(s,0,100,100)
    assert any('not explicitly specified' in x for x in w)
