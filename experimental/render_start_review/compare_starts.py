"""Disabled, offline proposal. Never imports or changes an evaluation/acceptance loop."""
import copy
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from coffee_replay_state import snapshot_metadata,compare_snapshots
from coffee_training_common import sha

PROPOSED_POLICY = dict(schema='proposed-render-start-v1',enabled=False,
    image_size=[1024,1024],image_mode='RGB',maximum_channel_delta=2,
    maximum_mean_absolute_channel_delta=0.25,
    metadata='Exact full reported metadata; no numeric or bounding-box tolerance',
    bookkeeping=['sequenceId','currentTime'],
    unordered_membership='Unique receptacleObjectIds membership only',
    scope='Offline review only; model inputs may differ within the stated bound')
FIELDS=('name','objectType','isDirty','isFilledWithLiquid','fillLiquid',
        'isPickedUp','parentReceptacles','isToggled','isOpen','visible')


def normalized_metadata(metadata):
    value=copy.deepcopy(metadata)
    if (value.get('screenWidth')!=1024 or value.get('screenHeight')!=1024
            or not isinstance(value.get('sceneName'),str)
            or not isinstance(value.get('cameraPosition'),dict)
            or set(value['cameraPosition'])!={'x','y','z'}):
        raise ValueError('Missing complete declared image/camera metadata')
    for obj in value.get('objects',[]):
        if not all(key in obj for key in ('axisAlignedBoundingBox','objectOrientedBoundingBox')):
            raise ValueError('Missing object geometry metadata')
        ids=obj.get('receptacleObjectIds')
        if ids is not None:
            if (not isinstance(ids,list) or not all(type(x) is str and x for x in ids)
                    or len(ids)!=len(set(ids))):
                raise ValueError('Receptacle contents must be unique nonempty IDs')
            obj['receptacleObjectIds']=sorted(ids)
    audit=dict(agent=value.get('agent'),inventory=value.get('inventoryObjects'),
        objects=[{k:obj.get(k) for k in FIELDS} for obj in value.get('objects',[])],goals={})
    return snapshot_metadata(value,audit)


def compare_starts(left_metadata,right_metadata,left_image,right_image):
    """Return a proposal verdict, never a production pass or reference acceptance."""
    state=compare_snapshots(normalized_metadata(left_metadata),normalized_metadata(right_metadata))
    arrays=[]
    for path in (left_image,right_image):
        with Image.open(path) as image:
            if image.format!='PNG' or image.mode!='RGB' or image.size!=(1024,1024):
                raise ValueError('Expected original 1024x1024 RGB PNG; no conversion is allowed')
            arrays.append(np.array(image,dtype=np.int16))
    difference=np.abs(arrays[0]-arrays[1])
    maximum=int(difference.max());mean=float(difference.mean())
    image_bound=(maximum<=PROPOSED_POLICY['maximum_channel_delta']
                 and mean<=PROPOSED_POLICY['maximum_mean_absolute_channel_delta'])
    return dict(policy=copy.deepcopy(PROPOSED_POLICY),
        proposal_would_match=state['physical_equal'] and image_bound,
        exact_reported_state=state['physical_equal'],state_comparison=state,
        exact_png=sha(left_image)==sha(right_image),exact_pixels=maximum==0,
        maximum_channel_delta=maximum,mean_absolute_channel_delta=mean,
        differing_pixels=int(np.any(difference!=0,axis=2).sum()),
        image_sha256=dict(left=sha(left_image),right=sha(right_image)),
        training_or_reference_acceptance=False)
