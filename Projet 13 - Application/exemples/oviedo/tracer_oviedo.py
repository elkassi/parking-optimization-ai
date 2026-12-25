"""Geometry-only reconstruction. Run with the parking application on PYTHONPATH.
HUCA, Oviedo, level -2. Fig. 1 (plan only), Garcia-Gonzalez et al. (2022).
https://doi.org/10.3390/powders1040013   https://creativecommons.org/licenses/by/4.0/
"""
import hashlib
import json
from pathlib import Path
from collections import Counter
from math import sqrt
import ezdxf
from shapely.geometry import Polygon
from parking.cad import load_plan
from parking.models import Settings

HERE=Path(__file__).resolve().parent
OUT=HERE/'Oviedo_HUCA_N2_approximation.dxf'
# Rigid local axes derived from the long side. Rows increase from top to bottom.
# Vertices read on the source plan at 3277 x 1842, then rounded in local axes.
# No geographic location, no spatial registration.
W,H=1049,1562
footprint=[(0,0),(893,0),(893,65),(W,65),(W,H),(0,H)]
scale=sqrt(9643.0/Polygon(footprint).area)
def point(x,y):
    return (x*scale,(H-y)*scale)
doc=ezdxf.new('R2013',units=6)
doc.header['$PROJECTNAME']='HUCA N-2 | ESTIMATION | figure 1 | doi.org/10.3390/powders1040013'
layer_colors={'A_EMPRISE':7,'A_EXCLUSION':1,'A_POTEAU':4,'A_RAMPE':6}
for layer,color in layer_colors.items():
    doc.layers.add(layer,color=color)
m=doc.modelspace()
marks=[]
def poly(layer,pts,meaning):
    positions=[point(*p) for p in pts]
    obj=m.add_lwpolyline(positions,close=True,dxfattribs={'layer':layer})
    marks.append(dict(handle=obj.dxf.handle,calque=layer,description=meaning,sommets_m=positions))
poly('A_EMPRISE',footprint,'Contour extérieur schématisé, décroché conservé')
blocks=[
(32,3,71,58,'Petit local nord-ouest'),
(357,145,420,180,'Local au bout de la deuxième rangée'),
(148,311,265,377,'Noyau de circulation 1'),
(782,406,901,471,'Noyau de circulation 2'),
(148,1091,265,1156,'Noyau de circulation 3'),
(784,1185,902,1251,'Noyau de circulation 4'),
(981,1282,1045,1557,'Enveloppe des locaux en rive sud-est, simplifiée'),
(4,145,69,339,'Rampe probable ouest, sortie indiquée sur le dessin'),
(980,337,1044,531,'Rampe probable est, côté arrivée'),
]
for x1,y1,x2,y2,desc in blocks:
    poly('A_RAMPE' if desc.startswith('Rampe') else 'A_EXCLUSION',
         [(x1,y1),(x2,y1),(x2,y2),(x1,y2)],desc)
# Position of individually observed small ring symbols after straightening.
# Double symbols retained. Omit unreadable or uncertain symbols at cores, ramps, labels.
rows=[
(50, [161,265,368,465,472,576,680,784]),
(148,[160,264,466,472,576,680,784,887]),
(245,[161,265,369,465,472,576,680,784,888,981]),
(342,[369,465,473,575,680,783,888]),
(440,[161,265,369,466,472,576,680]),
(537,[57,161,265,369,465,473,577,680,784,887]),
(634,[58,162,265,368,466,473,576,680,784,888]),
(732,[57,161,265,369,465,473,576,680,784,888]),
(829,[58,162,265,369,466,473,577,681,785,888,980]),
(926,[57,161,265,370,466,473,576,680,784,888,981]),
(1024,[57,161,265,369,466,473,577,681,785,889,981]),
(1121,[58,369,466,473,577,680,784,888]),
(1219,[57,161,265,369,466,473,577,681]),
(1316,[57,161,265,369,466,473,577,680,785,889]),
(1414,[57,161,265,369,466,473,577,681,785,889]),
(1511,[162,266,369,466,473,576,680,785,889]),
]
# Use a representative radius of 3.5 in drawing units, not an as-built dimension.
for y,columns in rows:
    for x in columns:
        center=point(x,y)
        obj=m.add_circle(center,3.5*scale,dxfattribs={'layer':'A_POTEAU'})
        marks.append(dict(handle=obj.dxf.handle,calque='A_POTEAU',description='Poteau présumé',
                          centre_m=center,rayon_m=3.5*scale))
doc.saveas(OUT)
raw=OUT.read_bytes()
assert not ezdxf.readfile(OUT).audit().errors
p=load_plan(OUT.name,raw,Settings())
assert not p.unclassified_layers and not p.warnings
assert abs(p.boundary.area-9643)<0.01
assert len(p.features)==len(marks)
meta=dict(source='Garcia-Gonzalez et al., Powders 2022, figure 1, partie gauche',
          doi='https://doi.org/10.3390/powders1040013',licence='https://creativecommons.org/licenses/by/4.0/',
          modifications='Tracé local approximatif, rotation, simplification, annotation, échelle par la surface.',
          plan=OUT.name,sha256=hashlib.sha256(raw).hexdigest(),version=doc.dxfversion,
          usage='Essais de lecture et de calcul uniquement. Les dimensions et accès réels restent inconnus.',
          aire_source_m2=9643,dimensions_estimees_m=[W*scale,H*scale],m_par_pixel_estime=scale,
          acces_vehicule_confirmes=None,acces_pieton_confirmes=None,capacite_manuelle_niveau=None,
          objets_lus=dict(Counter(x.kind for x in p.features)),annotations=marks)
print({k:v for k,v in meta.items() if k!='annotations'})
(HERE/'Oviedo_HUCA_N2_annotations.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf8')
