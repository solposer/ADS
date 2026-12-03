import base64,io,json,os,re,shutil,subprocess,tempfile,uuid,hashlib
from pathlib import Path
from PIL import Image,ImageOps
from analitica import RUN,REC,now

def reconocer(raw):
    exe=os.environ.get('TESSERACT_CMD') or shutil.which('tesseract')
    if not exe:
        exe=next((str(p) for p in [Path('C:/Program Files/Tesseract-OCR/tesseract.exe')] if p.exists()),None)
    if not exe: raise ValueError('Instale Tesseract OCR 5 y el idioma inglés; consulte LEEME.txt.')
    try:
        im=Image.open(io.BytesIO(raw)); im.verify(); im=Image.open(io.BytesIO(raw))
        if im.width*im.height>12000000: raise ValueError('Imagen demasiado grande')
        im=ImageOps.autocontrast(ImageOps.grayscale(ImageOps.exif_transpose(im)))
    except Exception as e: raise ValueError('Imagen inválida o demasiado grande.') from e
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'label.png';im.save(p)
        proc=subprocess.run([exe,str(p),'stdout','-l','eng','--psm','6'],capture_output=True,text=True,timeout=20)
        if proc.returncode:raise ValueError('Error del motor OCR: '+proc.stderr[:150])
    txt=proc.stdout.upper(); fields={}
    for k in ['ORDEN','SKU','MODELO','SERIE']:
        m=re.findall(r'^\s*'+k+r'\s*[:=]\s*([A-Z0-9][A-Z0-9./_-]*)\s*$',txt,re.M)
        fields[k]=m[0] if len(m)==1 else None
    return txt,fields

def comparar(fields,expected):
    return 'COINCIDE' if all(fields.get(k)==str(v).upper() for k,v in expected.items()) else 'VALIDACION_MANUAL'

def decidir(app,body):
    ref=int(body['unidad_id']); raw=base64.b64decode(body['imagen'],validate=True)
    r=app.bd.uno('SELECT p.codigo_pedido,d.sku,pr.modelo,u.serie_esperada,u.estado_validacion FROM unidad_pedido u JOIN detalle_pedido d ON d.detalle_id=u.detalle_id JOIN pedido p ON p.pedido_id=d.pedido_id JOIN producto pr ON pr.sku=d.sku WHERE u.unidad_id=:id',{'id':ref})
    if not r or r['estado_validacion'] not in ('PENDIENTE','BLOQUEADA'):raise ValueError('Unidad no elegible.')
    expected=dict(ORDEN=r['codigo_pedido'],SKU=r['sku'],MODELO=r['modelo'],SERIE=r['serie_esperada'])
    txt,fields=reconocer(raw); result=comparar(fields,expected); run=str(uuid.uuid4())
    out=dict(resultado=result,detectado=fields,esperado=expected,texto=txt,recomendacion='Coincidencia OCR; confirmar según procedimiento de packing.' if result=='COINCIDE' else 'Mantener bloqueo operativo y derivar a validación manual.',estado_modificado=False)
    with app.bd.engine.begin() as c:
        c.execute(RUN.insert().values(ejecucion_id=run,fecha_hora=now(),origen='OCR preentrenado',metricas_json=json.dumps({'tipo':'OCR','modelo':'Tesseract 5 LSTM'})))
        rid=c.execute(REC.insert().values(ejecucion_id=run,fecha_hora=now(),herramienta='ocr',referencia=str(ref),entrada_json=json.dumps({'unidad_id':ref,'sha256':hashlib.sha256(raw).hexdigest()}),resultado_json=json.dumps(out,ensure_ascii=False))).lastrowid
    return dict(out,recomendacion_id=rid)
