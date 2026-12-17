import bpy
import random
from geometry import box, material
obj = box('sample', (1 + random.random(), 1, 1), bevel=0.05)
obj.data.materials.append(material('sample', (0.4, 0.3, 0.2, 1)))
