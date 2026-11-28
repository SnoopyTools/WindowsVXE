import unittest
from pathlib import Path
from source_tools import mask
from studio import end_group
from screen_removal import candidates
class ScreenTests(unittest.TestCase):
    def scan(self,*src):
        return candidates({Path(str(i)+'.swift'):(s,mask(s)) for i,s in enumerate(src)},end_group)
    def test_unused(self):
        self.assertEqual(self.scan('private struct Old: View { var body: some View { Text("old") } }')[0][-1],'Old')
    def test_reference(self):
        self.assertFalse(self.scan('private struct Old: View { var body: some View { Text("old") } }','let x = Old()'))
    def test_unsafe(self):
        for s in ['struct Old: View {}','@available(iOS 16, *)\nprivate struct Old: View {}','struct Wrapper {\nprivate struct Old: View {}\n}','#if DEBUG\nprivate struct Old: View {}\n#endif']:
            self.assertFalse(self.scan(s))
if __name__=='__main__': unittest.main()
