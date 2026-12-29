import copy
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_starts import compare_starts,PROPOSED_POLICY


class ProposedStartTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        root=Path(folder.name);self.left=root/'left.png';self.right=root/'right.png'
        self.pixels=np.full((1024,1024,3),100,dtype=np.uint8)
        Image.fromarray(self.pixels).save(self.left);Image.fromarray(self.pixels).save(self.right)
        vector=dict(x=0.0,y=0.0,z=0.0)
        self.meta=dict(sceneName='FloorPlan9',screenWidth=1024,screenHeight=1024,
            cameraPosition=copy.deepcopy(vector),currentTime=1.0,inventoryObjects=[],
            agent=dict(position=copy.deepcopy(vector),rotation=copy.deepcopy(vector),
                       cameraHorizon=0.0,isStanding=True),
            objects=[dict(name='Mug_real',objectId='mug',objectType='Mug',
                position=copy.deepcopy(vector),rotation=copy.deepcopy(vector),isDirty=False,
                axisAlignedBoundingBox={'center':copy.deepcopy(vector)},objectOrientedBoundingBox=None,
                receptacleObjectIds=['a','b'])])

    def compare(self,meta=None):
        return compare_starts(self.meta,self.meta if meta is None else meta,self.left,self.right)

    def test_exact_images_and_metadata_match_but_policy_stays_disabled(self):
        result=self.compare()
        self.assertTrue(result['proposal_would_match']);self.assertTrue(result['exact_png'])
        self.assertFalse(result['policy']['enabled']);self.assertFalse(result['training_or_reference_acceptance'])

    def test_small_bounded_noise_is_reported_as_approximate(self):
        pixels=self.pixels.copy();pixels[:10,:10]+=2
        Image.fromarray(pixels).save(self.right)
        result=self.compare();self.assertTrue(result['proposal_would_match'])
        self.assertFalse(result['exact_pixels']);self.assertEqual(result['maximum_channel_delta'],2)

    def test_large_local_visual_change_fails_even_with_tiny_average(self):
        pixels=self.pixels.copy();pixels[0,0]+=20
        Image.fromarray(pixels).save(self.right)
        self.assertFalse(self.compare()['proposal_would_match'])

    def test_global_brightness_change_fails_even_when_each_channel_is_within_two(self):
        Image.fromarray(self.pixels+1).save(self.right)
        self.assertFalse(self.compare()['proposal_would_match'])

    def test_any_object_camera_pose_or_discrete_state_change_fails(self):
        for field in ('object_position','camera_position','agent_rotation','isDirty','bbox','unknown'):
            changed=copy.deepcopy(self.meta)
            if field=='object_position':changed['objects'][0]['position']['x']+=1e-10
            elif field=='camera_position':changed['cameraPosition']['x']+=1e-10
            elif field=='agent_rotation':changed['agent']['rotation']['y']+=1e-10
            elif field=='isDirty':changed['objects'][0]['isDirty']=True
            elif field=='bbox':changed['objects'][0]['axisAlignedBoundingBox']['center']['x']+=1e-10
            else:changed['unrecognized_physics_field']='changed'
            with self.subTest(field=field):self.assertFalse(self.compare(changed)['proposal_would_match'])

    def test_only_clock_and_unique_content_id_order_can_be_normalized(self):
        changed=copy.deepcopy(self.meta);changed['currentTime']=123.0
        changed['objects'][0]['receptacleObjectIds'].reverse()
        self.assertTrue(self.compare(changed)['proposal_would_match'])
        changed['objects'][0]['receptacleObjectIds']=['a','different']
        self.assertFalse(self.compare(changed)['proposal_would_match'])
        changed['objects'][0]['receptacleObjectIds']=['a','a']
        with self.assertRaises(ValueError):self.compare(changed)

    def test_missing_geometry_or_changed_image_resolution_fails_closed(self):
        changed=copy.deepcopy(self.meta);del changed['objects'][0]['axisAlignedBoundingBox']
        with self.assertRaises(ValueError):self.compare(changed)
        Image.fromarray(self.pixels[:512]).save(self.right)
        with self.assertRaises(ValueError):self.compare()


if __name__=='__main__':unittest.main()
