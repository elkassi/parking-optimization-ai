"""Schémas de test simplifiés de deux sous-sols. Cotes et symboles à vérifier."""
from pathlib import Path
import sys,os,hashlib,json,collections
import ezdxf
from shapely.geometry import LineString,Polygon,box
from shapely.ops import unary_union
sys.path.insert(0,str(Path.cwd()))
from parking.cad import load_plan
from parking.models import Settings
from parking.optimize import analyse
from parking.exports import pdf_export,result_data
dst=Path(__file__).resolve().parent
link="https://fr.scribd.com/document/850544302/Plans-Archietcture-Complexe-Touristique-Et-Sportif-HM-31-01-2025-compressed"
def build(name,page,scale,outline,gate,walk,blocks,posts):
 doc=ezdxf.new('R2010');doc.units=6
 color={'EMPRISE':7,'MUR':8,'EXCLUSION':9,'POTEAU':1,'ACCES_PIETON':3,'ACCES_VEHICULE':5,'ESCALIER':4,'RAMPE':6,'ASCENSEUR':2}
 for k,c in color.items():doc.layers.add(k,color=c)
 m=doc.modelspace()
 contour=Polygon(outline)
 assert contour.is_valid
 x0,_,_,y0=contour.bounds
 def conv(p):return round((p[0]-x0)/scale,6),round((y0-p[1])/scale,6)
 def poly(k,points):m.add_lwpolyline([conv(t) for t in points],close=True,dxfattribs={'layer':k})
 poly("EMPRISE",outline)
 # Les traits de murs de rive suivent l'emprise, sauf le seuil du véhicule.
 for a,b in zip(outline,outline[1:]+outline[:1]):
    if {a,b}!=set(gate):
        m.add_line(conv(a),conv(b),dxfattribs={'layer':'MUR'})
 for typ,entry in [('ACCES_VEHICULE',gate),('ACCES_PIETON',walk)]:
    m.add_line(*[conv(q) for q in entry],dxfattribs={'layer':typ})
 for typ,pts in blocks:poly(typ,pts)
 for x,y,w,h in posts:
    poly('POTEAU',list(box(x-w/2,y-h/2,x+w/2,y+h/2).exterior.coords)[:-1])
 file=dst/(name+'.dxf')
 if not file.exists():doc.saveas(file)
 raw=file.read_bytes()
 result=dict(source=link,page=page,fichier=file.name,sha256=hashlib.sha256(raw).hexdigest(),
   echelle_estimee_px_par_m=scale,acces_m_estime=round(LineString(gate).length/scale,3),
   statut="Schéma interprété pour essai. Ni relevé, ni plan d'exécution. Piliers présumés.",
   essais=[])
 for w in ([6,4.0] if page==5 else [6,3.0]):
    s=Settings(aisle_width=w)
    p=load_plan(file.name,raw,s)
    result['surface_m2']=round(p.boundary.area,2)
    result['objets']=dict(collections.Counter(f.kind for f in p.features))
    result['formes']=[dict(type=f.kind,points=list(f.geometry.exterior.coords if f.geometry.geom_type=='Polygon' else f.geometry.coords)) for f in p.features if f.kind!='emprise']
    result['contour']=list(p.boundary.exterior.coords)
    a=analyse(p,s)
    result['essais'].append(dict(largeur_voie=w,variantes=[a.indicators(l) for l in a.layouts],essais=a.trials,notes=a.notes))
 print(name,result['acces_m_estime'],result['surface_m2'],result['objets'],[(x['largeur_voie'],len(x['variantes'])) for x in result['essais']])
 (dst/(name+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
def rect(x1,y1,x2,y2):return [(x1,y1),(x1,y2),(x2,y2),(x2,y1)]
# Plan de la résidence, extrémité de la rampe sur le bord nord de la surface de roulage.
build('Tanger_Mghogha_05_rampe_estimation',5,19.2,
 [(208,640),(208,454),(262,454),(262,380),(387,189),(548,189),(548,227),(748,227),(837,242),(1135,287),(1224,287),(1224,640)],
 [(748,227),(837,242)],[(915,365),(915,398)],
 [('EXCLUSION',[(208,640),(208,454),(262,454),(262,380),(387,189),(548,189),(548,227),(611,227),(611,373),(550,373),(550,640)]),
 ('MUR',rect(546,418,551,638)),('ESCALIER',rect(397,347,509,418)),
 ('ESCALIER',rect(921,347,1034,418)),('MUR',rect(1003,414,1035,466)),
 ('EXCLUSION',[(837,242),(936,257),(929,294),(830,294)]),
 ('RAMPE',[(748,227),(755,130),(1012,172),(1000,265),(837,242)])],
 [(711,397,7,14),(871,397,7,14),(711,549,7,14),(872,549,7,14),(1033,549,7,14),(712,638,7,7)])
# Seuil du monte-voitures intérieur représenté comme un décroché.
build('Tanger_Mghogha_02_monte_voitures_estimation',2,19.4,
 [(340,598),(340,375),(794,375),(794,450),(915,450),(915,434),(915,388),(915,375),(1284,375),(1284,598)],
 [(915,434),(915,388)],[(760,447),(789,447)],
 [('EXCLUSION',rect(570,375,672,443)),('ESCALIER',rect(676,375,758,443)),
 ('ASCENSEUR',rect(794,375,914,448)),('MUR',rect(791,388,797,448)),('MUR',rect(792,442,914,449))],
 [(445,441,7,8),(562,440,7,8),(1141,486,10,7),(1143,596,9,5)])
