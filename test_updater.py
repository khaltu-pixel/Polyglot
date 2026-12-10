"""Updater tests. The 1.0.1 updater (as installed on users' machines) must accept the new release."""
import hashlib, importlib.util, json, subprocess, tempfile, unittest
from pathlib import Path
import updater
HERE=Path(__file__).resolve().parent
OLD_COMMIT='8d068b59108973620da170745c96bee6bd13fcc9'     # POLYGLOT 1.0.1

def manifest(files,version='9.9.9'):
 return {'version':version,'commit':'0'*40,'files':{f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in files}}

def fake_get(path,ref='main'):return (HERE/path).read_bytes()

class Updater(unittest.TestCase):
 def install_dir(self):
  d=tempfile.TemporaryDirectory();root=Path(d.name)
  for f in ('app.py','core.py','workshop.py','setup_model.py','updater.py','README.txt','assets/style.css','assets/sky.jpg'):
   (root/f).parent.mkdir(parents=True,exist_ok=True);(root/f).write_text('old '+f)
  (root/'model').mkdir();(root/'model/model.bin').write_text('MODEL');(root/'cache.sqlite3').write_text('CACHE')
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
 def test_release_installs_with_the_1_0_1_updater(self):
  """The real 1.0.1 updater must accept the files listed in update-manifest.json."""
  try:old=subprocess.run(['git','-C',str(HERE),'show',f'{OLD_COMMIT}:updater.py'],capture_output=True,check=True).stdout
  except (subprocess.CalledProcessError,OSError):self.skipTest('1.0.1 non disponible (git fetch --depth=1 origin '+OLD_COMMIT+')')
  d,root=self.install_dir()
  with d,tempfile.TemporaryDirectory() as t:
   (Path(t)/'old_updater.py').write_bytes(old)
   spec=importlib.util.spec_from_file_location('old_updater',Path(t)/'old_updater.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
   self.assertEqual(mod.VERSION,'1.0.1')
   m=json.loads((HERE/'update-manifest.json').read_text())
   self.assertEqual(m['version'],updater.VERSION)
   mod.get=fake_get
   for f,h in m['files'].items():self.assertEqual(hashlib.sha256((HERE/f).read_bytes()).hexdigest(),h,f)
   mod.install(m,root)
   for f in m['files']:self.assertEqual((root/f).read_bytes(),(HERE/f).read_bytes(),f)
   self.assertEqual((root/'model/model.bin').read_text(),'MODEL');self.assertEqual((root/'cache.sqlite3').read_text(),'CACHE')

if __name__=='__main__':unittest.main()
