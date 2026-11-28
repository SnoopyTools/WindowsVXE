import pytest
from recursive_discovery import screen_boundary,suggest
from test_semantic_protection import fixture

@pytest.mark.parametrize('header',['private struct Screen: View','private struct Screen: SwiftUI.View','private final class Screen: UIViewController','private class Screen: UIKit.UIViewController'])
def test_screen_boundary(header):
    assert screen_boundary(header+' {\n var title: String { "}" }\n}\n',1,'Screen')==(1,3)

@pytest.mark.parametrize('source,line', [('struct Screen: View {}',1),('private struct Screen: View {} ; func f() {}',1),('@available(iOS 16, *)\nprivate struct Screen: View {}',2),('struct Outer {\nprivate struct Screen: View {}\n}',2),('private struct Screen: View {',1),('private struct Screen: View {}\n#if DEBUG\n#endif',1),('private struct Screen: View { var s = /}/ }',1)])
def test_reject(source,line):
    assert screen_boundary(source,line,'Screen') is None

@pytest.mark.parametrize('blocker',['none','member','storyboard','shared'])
def test_suggestions(tmp_path,blocker):
    a='func feature() { Screen() }\n'; b='private struct Screen: View {\n func helper() {}\n}\n'
    sources={'A.swift':a,'B.swift':b}; rows=[('s','Screen','A.swift',1,18,4),('s','Screen','B.swift',1,16,2),('h','helper()','B.swift',2,7,2)]
    if blocker=='member':
        sources['C.swift']='helper()\n';rows.append(('h','helper()','C.swift',1,1,4))
    if blocker=='shared':
        sources['C.swift']='Screen()\n';rows.append(('s','Screen','C.swift',1,1,4))
    if blocker=='storyboard':(tmp_path/'Main.storyboard').write_text('<viewController customClass="Screen"/>')
    idx=fixture(tmp_path,sources,rows)
    assert suggest(tmp_path,idx,[('A.swift',1,1)])==[]
    assert suggest(tmp_path,idx,[('A.swift',1,1)],include_screens=True)==([('B.swift',1,3)] if blocker=='none' else [])
    assert (tmp_path/'B.swift').read_text()==b
