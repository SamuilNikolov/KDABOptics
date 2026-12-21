"""Resolve only the project's configured Cesium ion asset token. Never log or persist it."""
from pathlib import Path
import os,re
ASSET=2275207
def token():
    supplied=os.environ.get('CESIUM_ION_TOKEN') or os.environ.get('KDAB_ION_TOKEN')
    if supplied:return supplied.strip()
    # The user's CesiumIonSaaS settings asset belongs to a different engine version.
    # Read only its single serialized project token, never copy the asset into this project.
    project=Path.home()/'OneDrive'/'Документи'/'Unreal Projects'/'ADSB_Spoof'
    config=project/'Content/CesiumSettings/CesiumIonServers/CesiumIonSaaS.uasset'
    if config.is_file():
        data=config.read_bytes()
        items=re.findall(rb'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+(?=\x00)',data)
        if b'DefaultIonAccessToken' in data and len(set(items))==1:return items[0].decode('ascii')
    raise ValueError('No unambiguous project access token for Google 3D Tiles. Set CESIUM_ION_TOKEN for this process.')
if __name__=='__main__':
    print('Google Photorealistic 3D Tiles project access configured:',bool(token()))
