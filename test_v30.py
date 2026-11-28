import unittest,shlex
from remote_mac import *
class RemoteMacTests(unittest.TestCase):
 def test_host(self):
  for h in ['-oProxyCommand=x','a b','a;ls','']:
   with self.assertRaises(ValueError):host_name(h)
 def test_tunnel(self):
  self.assertIn('127.0.0.1:15900:127.0.0.1:5900',tunnel_command('mac'))
  with self.assertRaises(ValueError):tunnel_command('mac',22)
 def test_quote(self):
  cmd=ssh_command('mac',['echo','hello; false'])
  self.assertEqual(shlex.split(cmd[-1]),['echo','hello; false'])
 def test_build(self):
  cmd=build_command('mac','/Users/me/My App.xcodeproj','My App','12345678-1234-1234-1234-123456789abc')
  self.assertIn('/Users/me/My App.xcodeproj',shlex.split(cmd[-1]))
if __name__=='__main__':unittest.main()
