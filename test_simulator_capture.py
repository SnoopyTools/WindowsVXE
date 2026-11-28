import base64,json,shlex,struct,unittest
from simulator_capture import *

UID='12345678-1234-1234-1234-123456789abc'
class CaptureTests(unittest.TestCase):
    def test_devices(self):
        item=dict(udid=UID,name='iPhone',state='Booted')
        raw=json.dumps({'devices':{'com.apple.CoreSimulator.SimRuntime.iOS-18-0':[item,dict(item,isAvailable=False)],'com.apple.CoreSimulator.SimRuntime.watchOS-11-0':[item]}})
        self.assertEqual(parse_devices(raw),[(UID,'iPhone','iOS-18-0','Booted')])
    def test_capture_command(self):
        args=shlex.split(capture_command('mac',UID)[-1]);self.assertEqual(args[-1],UID);self.assertIn('trap',args[2]);self.assertIn('>&2',args[2])
    def test_invalid_device(self):
        with self.assertRaises(ValueError):capture_command('mac',';bad')
    def test_decode(self):
        png=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'+struct.pack('>II',480,800)+b'\0'*9
        data=base64.b64encode(png).decode();self.assertEqual(decode_capture(data+'\n'),(data,480,800))
    def test_invalid_capture(self):
        for data in ['not base64!',base64.b64encode(b'hello').decode(),base64.b64encode(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'+struct.pack('>II',99999,1)+b'\0'*9).decode()]:
            with self.assertRaises(ValueError):decode_capture(data)
