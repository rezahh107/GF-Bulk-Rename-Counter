"""Independent synthetic membership/hash and archive-structure negative controls."""
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import tempfile
import unittest
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('bdfgf_identity', ROOT/'scripts/release/bdfgf_identity.py')
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)


class DependencyIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.archive = Path(self.tmp.name)/'fixture.zip'
        self.prefix = subject.SLUG+'/'
        self.data = {subject.HOST: b'host fixture', 'readme.txt': b'Tested up to: 7.2\n', subject.SLUG+'.php': b'plugin fixture', 'vendor/autoload.php': b'autoload fixture'}
        self.data.update({f'fixture/{i}.txt': str(i).encode() for i in range(33)})
        self.expected = {name: [hashlib.sha256(data).hexdigest()] for name, data in self.data.items()}
        host = self.data[subject.HOST]
        self.host = hashlib.sha1(b'blob '+str(len(host)).encode()+b'\0'+host).hexdigest()
        self.contract = {'schema': 1, 'plugin': subject.SLUG, 'version': '4.2.0', 'reference': subject.REFERENCE, 'reference_sha256': 'a'*64, 'files': self.expected}

    def pack(self, data=None, extra=(), compression=zipfile.ZIP_DEFLATED):
        if data is None:
            data = self.data
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with zipfile.ZipFile(self.archive, 'w', compression=compression) as z:
                for name, content in data.items():
                    z.writestr(self.prefix+name, content)
                for name, content, mode in extra:
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = mode << 16
                    z.writestr(info, content)

    def admit(self):
        files = subject.load_contract(json.dumps(self.contract).encode())
        return subject.admit(self.archive, files, self.host)

    def test_valid_and_identical_content_repack(self):
        self.pack(extra=[(self.prefix, b'', stat.S_IFDIR | 0o755)])
        old = self.archive.read_bytes()
        result = self.admit()
        self.pack(dict(reversed(list(self.data.items()))), compression=zipfile.ZIP_STORED)
        self.assertNotEqual(self.archive.read_bytes(), old)
        self.assertEqual(self.admit(), result)
        self.assertEqual(result, {self.prefix+k:v for k,v in self.data.items()})

    def test_missing_extra_changed_readme_and_host(self):
        for case in ('missing', 'extra', 'changed', 'readme', 'host'):
            data = dict(self.data)
            if case == 'missing': data.pop('vendor/autoload.php')
            elif case == 'extra': data['extra.php'] = b'extra'
            elif case == 'changed': data['fixture/0.txt'] = b'bad'
            elif case == 'readme': data['readme.txt'] = b'Tested up to: 9.0\n'
            else: data[subject.HOST] = b'wrong host'
            self.pack(data)
            with self.subTest(case=case), self.assertRaises(ValueError): self.admit()
        self.pack()
        with self.assertRaisesRegex(ValueError, 'upstream host blob'):
            subject.admit(self.archive, self.expected, 'f'*40)

    def test_duplicate_unsafe_and_nonregular(self):
        for name, value, mode in [(self.prefix+'readme.txt', self.data['readme.txt'], stat.S_IFREG|0o644), (self.prefix+'../unsafe', b'bad', stat.S_IFREG|0o644), ('/absolute', b'bad', stat.S_IFREG|0o644), (self.prefix+'unexpected/', b'', stat.S_IFDIR|0o755), (self.prefix+'symlink', b'target', stat.S_IFLNK|0o777)]:
            self.pack(extra=[(name,value,mode)])
            with self.subTest(name=name), self.assertRaises(ValueError): self.admit()
        data = dict(self.data)
        content = data.pop('readme.txt')
        self.pack(data, [(self.prefix+'readme.txt', content, stat.S_IFLNK|0o777)])
        with self.assertRaisesRegex(ValueError, 'nonregular'): self.admit()

    def test_crc_and_malformed_reference(self):
        self.pack(compression=zipfile.ZIP_STORED)
        data = self.archive.read_bytes().replace(b'host fixture', b'host alteree', 1)
        self.archive.write_bytes(data)
        with self.assertRaises((ValueError, zipfile.BadZipFile)): self.admit()
        for raw in (b'{}', b'{"schema":1,"schema":1}', json.dumps({**self.contract,'version':'4.2.1'}).encode(), json.dumps({**self.contract,'files':{**self.expected, 'readme.txt':['*']}}).encode()):
            with self.subTest(raw=raw[:30]), self.assertRaises(ValueError): subject.load_contract(raw)


if __name__ == '__main__':
    unittest.main()
