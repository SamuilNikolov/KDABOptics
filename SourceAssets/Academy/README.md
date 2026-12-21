# Training aircraft surface artwork

The project generates these three transparent texture atlases with `academy_paint.py` from geometric primitives, stripes and text. The typeface uses the locally installed Arial Bold. No font file is included. The lab identifiers and paint are fictional visual aids for the KDAB simulation. The wing motif is original. The text identifies the inspiration for the requested training fleet. These are not official university liveries or markings of particular aircraft.

Coordinates in the atlas represent 512 by 256 centimetres at four pixels per centimetre on each side of the fuselage. In the upper half the nose is on the left. The lower half has independent lettering for the opposite side. The owning Unreal material computes the coordinates in the moving mesh's local reference frame. Each generated texture is hashed in manifest.json. The FlightGear source meshes and their notices are in the separate Fleet directory.
