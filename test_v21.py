import unittest
from state_engine import *
class V21(unittest.TestCase):
    def test_shared(self):
        self.assertEqual(state_key('f',(0,99),1,'Toggle("a", isOn: $dark)','Toggle'),state_key('f',(0,99),30,'Toggle("b", isOn: $dark)','Toggle'))
    def test_scope(self):
        self.assertNotEqual(state_key('f',(0,99),1,'Toggle("a", isOn: $dark)','Toggle'),state_key('f',(100,199),101,'Toggle("a", isOn: $dark)','Toggle'))
    def test_initial(self):
        self.assertIs(initial('@State private var dark = true','dark'),True)
        self.assertEqual(initial('@State var name: String = "hello"','name'),'hello')
        self.assertEqual(initial('@State var speed = 2.5','speed'),2.5)
    def test_constant_range(self):
        self.assertTrue(constant('Toggle("a", isOn: .constant(true))'))
        self.assertEqual(slider_range('Slider(value: $speed, in: 1...10)'),(1,10))
    def test_secure(self):
        self.assertEqual(display('hello','SecureField'),'•••••')
