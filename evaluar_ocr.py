from PIL import Image,ImageDraw,ImageFont,ImageFilter
from pathlib import Path
import sqlite3,random,io,json,base64
from ocr_etiquetas import reconocer,comparar
from server import Aplicacion
from ocr_etiquetas import decidir
root=Path(__file__).parent; folder=root/'evidencias'/'ocr';folder.mkdir(exist_ok=True)
c=sqlite3.connect(root/'ripley_demo.db'); rows=c.execute("SELECT u.unidad_id,p.codigo_pedido,d.sku,pr.modelo,u.serie_esperada FROM unidad_pedido u JOIN detalle_pedido d USING(detalle_id) JOIN pedido p USING(pedido_id) JOIN producto pr USING(sku) WHERE u.estado_validacion IN ('PENDIENTE','BLOQUEADA') LIMIT 12").fetchall();c.close()
font=ImageFont.truetype('DejaVuSansMono.ttf',32); rng=random.Random(12); results=[]
for idx,row in enumerate(rows):
 ref,*vals=row; exp=dict(zip(['ORDEN','SKU','MODELO','SERIE'],vals));
 for mode in ['limpia','alterada','degradada']:
  fields=exp.copy(); expected='COINCIDE'
  if mode=='alterada':fields['SKU']='ERR999';expected='VALIDACION_MANUAL'
  im=Image.new('RGB',(1000,260),'white');d=ImageDraw.Draw(im)
  for j,(k,v) in enumerate(fields.items()):d.text((30,20+j*53),f'{k}: {v}',font=font,fill='black')
  if mode=='degradada':im=im.rotate(rng.choice([-3,3]),fillcolor='white').filter(ImageFilter.GaussianBlur(1.3))
  p=folder/f'{idx:02}_{mode}.png';im.save(p);txt,got=reconocer(p.read_bytes()); decision=comparar(got,exp); results.append(dict(archivo=p.name,unidad=ref,condicion=mode,verdad=expected,decision=decision,campos_correctos=sum(got[k]==str(v).upper() for k,v in fields.items()),campos=4))
report=dict(n=len(results),accuracy=sum(x['decision']==x['verdad'] for x in results)/len(results),field_accuracy=sum(x['campos_correctos'] for x in results)/(4*len(results)),false_accept=sum(x['decision']=='COINCIDE' and x['verdad']!='COINCIDE' for x in results),false_reject=sum(x['decision']!='COINCIDE' and x['verdad']=='COINCIDE' for x in results),casos=results)
app=Aplicacion('sqlite:///'+str(root/'ripley_demo.db'))
for mode in ['limpia','alterada']:
 p=folder/f'00_{mode}.png';report[mode]=decidir(app,{'unidad_id':rows[0][0],'imagen':base64.b64encode(p.read_bytes()).decode()})
(folder/'evaluacion.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print({k:v for k,v in report.items() if k!='casos'})
