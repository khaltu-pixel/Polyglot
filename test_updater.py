"""Updater tests. The 1.0.1 updater (as installed on users' machines) must accept the new release."""
import hashlib, importlib.util, json, subprocess, tempfile, unittest
from pathlib import Path
import updater
HERE=Path(__file__).resolve().parent
OLD={'1.8.0':'5ef89623ef5294369044779c6a1a02e64e36d0ac','1.7.0':'fcd58214c52f20fa4413df8f2400552452484f03','1.6.0':'010dc7a8eb1c72feff030e190181c348584e3e3a','1.5.0':'4db7e373594e82ae6c88048332fbb6a1bfb33d64','1.4.0':'bd22094c9b594b658357645bafd818f4786edc03','1.3.2':'9d432680c45040d2e6cf562c80f1154698db4e56','1.0.1':'8d068b59108973620da170745c96bee6bd13fcc9','1.1.1':'83ff61378186e3971288da9e80927dd844fb8fc4','1.2.0':'0be0ed0bea415a3b117d5e904a7e4bf51b5ac4e5'}   # updaters installed on users' machines

def manifest(files,version='9.9.9'):
 return {'version':version,'commit':'0'*40,'files':{f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in files}}

def fake_get(path,ref='main'):return (HERE/path).read_bytes()

class Updater(unittest.TestCase):
 def install_dir(self):
  d=tempfile.TemporaryDirectory();root=Path(d.name)
  for f in ('app.py','core.py','workshop.py','setup_model.py','updater.py','README.txt','assets/style.css','assets/sky.jpg'):
   (root/f).parent.mkdir(parents=True,exist_ok=True);(root/f).write_text('old '+f)
  (root/'model').mkdir();(root/'model/model.bin').write_text('MODEL');(root/'cache.sqlite3').write_text('CACHE')
  (root/'cpu-profiles.json').write_text('{}');(root/'glossaires').mkdir();(root/'glossaires/g.csv').write_text('GLOSS')
  return d,root
 def test_new_files_and_local_data_kept(self):
  d,root=self.install_dir()
  with d:
   updater.get=fake_get
   m=manifest(['core.py','test_core.py'])
   updater.install(m,root)
   self.assertEqual((root/'core.py').read_bytes(),(HERE/'core.py').read_bytes())
   self.assertTrue((root/'test_core.py').is_file())                     # new file accepted
   self.assertEqual((root/'model/model.bin').read_text(),'MODEL');self.assertEqual((root/'cache.sqlite3').read_text(),'CACHE')
   self.assertEqual((root/'.update-backup/core.py').read_text(),'old core.py')
 def test_second_github_host(self):
  """raw.githubusercontent.com blocked ('No route to host' on a user's Mac): api.github.com serves the file."""
  import urllib.request,io
  seen=[]
  def fake_urlopen(req,timeout=None):
   url=req.full_url;seen.append(url)
   if 'raw.githubusercontent.com' in url:raise OSError(65,'No route to host')
   self.assertEqual(req.get_header('Accept'),'application/vnd.github.raw')
   return io.BytesIO(b'DATA')
  real=urllib.request.urlopen;urllib.request.urlopen=fake_urlopen
  try:
   import importlib;u=importlib.reload(updater)
   self.assertEqual(u.get('core.py','a'*40),b'DATA')
   self.assertIn('api.github.com/repos/khaltu-pixel/Polyglot/contents/core.py?ref='+'a'*40,seen[1])
   def down(req,timeout=None):raise OSError(65,'No route to host')
   urllib.request.urlopen=down
   with self.assertRaises(OSError):u.get('core.py')
  finally:urllib.request.urlopen=real;importlib.reload(updater)
 def test_integrity_and_paths(self):
  d,root=self.install_dir()
  with d:
   updater.get=fake_get
   bad=manifest(['core.py']);bad['files']['core.py']='0'*64
   with self.assertRaises(ValueError):updater.install(bad,root)
   self.assertEqual((root/'core.py').read_text(),'old core.py')           # nothing replaced
   for evil in ('../x.py','model/model.bin','cache.sqlite3','requirements.txt','.venv/x.py'):
    m=manifest(['core.py']);m['files'][evil]='0'*64
    with self.assertRaises(ValueError):updater.install(m,root)
 def test_release_installs_with_the_published_updaters(self):
  """The real 1.0.1, 1.1.1, 1.2.0, 1.3.2, 1.4.0, 1.5.0, 1.6.0, 1.7.0 and 1.8.0 updaters must accept the files listed in update-manifest.json."""
  for version,commit in OLD.items():
   with self.subTest(version):
    try:old=subprocess.run(['git','-C',str(HERE),'show',f'{commit}:updater.py'],capture_output=True,check=True).stdout
    except (subprocess.CalledProcessError,OSError):self.skipTest(version+' non disponible (git fetch origin main)')
    d,root=self.install_dir()
    with d,tempfile.TemporaryDirectory() as t:
     (Path(t)/'old_updater.py').write_bytes(old)
     spec=importlib.util.spec_from_file_location('old_updater',Path(t)/'old_updater.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
     self.assertEqual(mod.VERSION,version)
     m=json.loads((HERE/'update-manifest.json').read_text())
     self.assertEqual(m['version'],updater.VERSION)
     mod.get=fake_get
     for f,h in m['files'].items():self.assertEqual(hashlib.sha256((HERE/f).read_bytes()).hexdigest(),h,f)
     mod.install(m,root)
     for f in m['files']:self.assertEqual((root/f).read_bytes(),(HERE/f).read_bytes(),f)
     self.assertEqual((root/'model/model.bin').read_text(),'MODEL');self.assertEqual((root/'cache.sqlite3').read_text(),'CACHE')
     self.assertEqual((root/'cpu-profiles.json').read_text(),'{}');self.assertEqual((root/'glossaires/g.csv').read_text(),'GLOSS')

if __name__=='__main__':unittest.main()
