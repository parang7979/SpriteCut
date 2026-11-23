import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from spritecut.animation.transition import transition
from spritecut.review.playback import read_clip


class TransitionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name, size, pivot, count in (("a",6,3,2),("b",8,4,3)):
            folder = self.root/name
            folder.mkdir()
            maps = {}
            for channel, ink in (("color",(170,80,40)),("normal",(128,128,255)),
                                 ("emissive",(255,180,50))):
                atlas = Image.new("RGBA",(size*count,size))
                for i in range(count):
                    xy = (i*size+pivot,pivot)
                    atlas.putpixel(xy,(*ink,180 if channel!="emissive" else 90))
                    atlas.putpixel((xy[0]+1,xy[1]),(*ink,255-i*30))
                maps[channel] = channel+".png"
                atlas.save(folder/maps[channel])
            frames = [dict(x=i*size,y=0,w=size,h=size,ms=40,contacts=[str(i)],root_x_px=-i)
                      for i in range(count)]
            manifest = dict(version=1,cell=[size,size],pivot=[pivot,pivot],
                            clips={name:dict(frames=frames,maps=maps,loop=name=="a",cycle_advance_px=1-count)})
            (folder/"clips.json").write_text(json.dumps(manifest))
        self.spec = {"frames":5,"ms":[20,30,40,50,60],
                     "from":{"manifest":"a/clips.json","clip":"a","points":{"pin":[3,3]}},
                     "to":{"manifest":"b/clips.json","clip":"b","points":{"pin":[4,4]},"frame":1}}

    def render(self):
        path = self.root/"recipe.json"
        path.write_text(json.dumps({"version":1,"clips":{"bridge":self.spec}}))
        return transition(path,self.root/"out")

    def test_registered_endpoints_timing_and_materials(self):
        output = self.render()
        for channel in ("color","normal","emissive"):
            meta,clip,tiles,times = read_clip(output,"bridge",channel=channel)
            self.assertEqual((meta["cell"],meta["pivot"]),([8,8],[4,4]))
            for name,index,actual in (("a",1,tiles[0]),("b",1,tiles[-1])):
                _,_,source,_ = read_clip(self.root/name/"clips.json",name,channel=channel)
                expected = Image.new("RGBA",(8,8))
                offset = 1 if name=="a" else 0
                expected.paste(source[index],(offset,offset))
                self.assertEqual(actual.tobytes(),expected.tobytes())
            self.assertEqual(times,self.spec["ms"])
            self.assertFalse(clip["loop"])
            self.assertEqual([f["contacts"] for f in clip["frames"]],[["1"],["0"],["0"],["0"],["1"]])
            self.assertEqual(clip["cycle_advance_px"],clip["frames"][-1]["root_x_px"])
            self.assertLess(clip["cycle_advance_px"],0)
            self.assertEqual(tiles[2].getpixel((4,4))[3],90 if channel=="emissive" else 180)
        with self.assertRaisesRegex(ValueError,"exists"):
            self.render()

    def test_moving_pin_transports_opaque_feature(self):
        from spritecut.animation.transition import inbetween
        a = np.zeros((3,9,9,4),np.uint8)
        a[:,3:6,1:4] = [[[[210,66,30,255]]],[[[128,128,255,255]]],[[[99,20,14,80]]]]
        b = np.roll(a,4,axis=2)
        pins = np.array([(0,0),(8,0),(8,8),(0,8),(2,4)],dtype=float)
        moved = pins.copy()
        moved[-1,0]+=4
        mid = inbetween((a,pins),(b,moved),.5)
        self.assertEqual(mid[0,4,4].tolist(),[210,66,30,255])
        self.assertEqual(mid[2,4,4,3],80)
        self.assertTrue(np.array_equal(mid[0,:,:,3],mid[1,:,:,3]))
        self.assertTrue((mid[2,:,:,3]<=mid[0,:,:,3]).all())

    def test_bad_registration_has_no_partial_output(self):
        self.spec["to"]["points"]={"other":[4,4]}
        with self.assertRaisesRegex(ValueError,"same named"):
            self.render()
        self.assertFalse((self.root/"out").exists())
        self.spec["to"]["points"]={"pin":[4,4],"duplicate":[4,4]}
        self.spec["from"]["points"]["duplicate"]=[3,3]
        with self.assertRaisesRegex(ValueError,"coincident"):
            self.render()
        self.assertFalse((self.root/"out").exists())
