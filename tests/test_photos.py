import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import gallery, photos

class Original(unittest.TestCase):
    raw = b'\xff\xd8\xfftest\x00\xff\xd9'
    url = 'https://yach-static.zhiyinlou.com/a.jpg'

    def msg(self, **fields):
        data = dict(fileOriginUrl=self.url, fileSize=len(self.raw))
        data.update(fields)
        return dict(content=json.dumps(dict(type=8,data=data)))

    def test_thumbnail(self):
        for data in [dict(fileThumbnailUrl=self.url), dict(fileOriginUrl=''),
                     dict(fileOriginUrl=self.url+'?quality=60'),dict(fileSize=100)]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                photos.validate(self.msg(**data),self.raw)

    def test_exact_copy(self):
        photos.validate(self.msg(),self.raw)
        with tempfile.TemporaryDirectory() as tmp, patch.object(photos,'cache',Path(tmp)), patch.object(gallery,'destination',Path(tmp)):
            (Path(tmp)/'origin').write_bytes(self.raw)
            self.assertFalse(gallery.export('origin','batch',1))
            self.assertTrue(gallery.export('origin','batch',1))
            (Path(tmp)/'origin').write_bytes(self.raw+b'changed')
            with self.assertRaises(ValueError):
                gallery.export('origin','batch',1)
            self.assertEqual((Path(tmp)/'batch/001.jpg').read_bytes(),self.raw)
