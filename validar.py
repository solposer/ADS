import json
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from analitica import *
from planificacion import plan
from ripley_lab08.servicios import BaseDatos

def evaluar(a):
    if not a.models:a.train()
    pc,ep=a.models;pack=a.bd.varios(PACK_SQL);eta=a.bd.varios(ETA_SQL)
    tr=[r for r in pack if str(r['fecha_hora'])[:4] in ('2023','2024')];lr=pipeline(LogisticRegression(class_weight='balanced',max_iter=2000));lr.fit([pack_features(r) for r in tr],[int(r['resultado']!='CORRECTO') for r in tr]);out={}
    for year in ('2025','2026'):
        p=[r for r in pack if str(r['fecha_hora'])[:4]==year];e=[r for r in eta if str(r['fecha_calculo'])[:4]==year];y=[int(r['resultado']!='CORRECTO') for r in p];x=[pack_features(r) for r in p];rf=pc.predict_proba(x)[:,1];lp=lr.predict_proba(x)[:,1];ey=[(dt(r['hora_real'])-dt(r['fecha_calculo'])).total_seconds()/60 for r in e];ee=ep.predict([eta_features(r) for r in e]);bb=[(dt(r['hora_estimada'])-dt(r['fecha_calculo'])).total_seconds()/60 for r in e];m=cls(y,rf>=.5,rf);tn,fp=m['matriz'][0];fn,tp=m['matriz'][1];out[year]=dict(n=len(e),packing=m,logistica=cls(y,lp>=.5,lp),eta=reg(ey,ee),base=reg(ey,bb),costos={str(k):[fp+k*fn,k*(fn+tp)] for k in (2,5,10)})
    lookup={r['pedido_id']:r for r in e};groups=defaultdict(list)
    for r in a.bd.varios('SELECT ruta_id,pedido_id FROM parada_ruta ORDER BY ruta_id,orden_parada'):
        if r['pedido_id'] in lookup:groups[r['ruta_id']].append(lookup[r['pedido_id']])
    errors=[];last=[]
    for g in groups.values():
        clock=dt(g[0]['fecha_calculo'])
        for r in g:
            clock+=timedelta(minutes=max(3,float(ep.predict([eta_features(dict(r,fecha_calculo=ts(clock)))])[0])));errors.append(abs((clock-dt(r['hora_real'])).total_seconds()/60));clock+=timedelta(minutes=13)
        last.append(errors[-1])
    out['encadenado']=dict(rutas=len(groups),paradas=len(errors),mae=float(np.mean(errors)),ultima=float(np.mean(last)))
    return out

def escenarios(a):
    pool=a.bd.varios("SELECT p.pedido_id,p.codigo_pedido,p.fecha_prometida,d.latitud,d.longitud,SUM(dp.cantidad*pr.peso_kg) peso,SUM(dp.cantidad*pr.volumen_m3) volumen FROM pedido p JOIN direccion_entrega d ON d.direccion_id=p.direccion_id JOIN detalle_pedido dp ON dp.pedido_id=p.pedido_id JOIN producto pr ON pr.sku=dp.sku WHERE p.codigo_pedido LIKE 'L10-DUMMY-%' GROUP BY p.pedido_id,p.codigo_pedido,p.fecha_prometida,d.latitud,d.longitud ORDER BY p.pedido_id LIMIT 50")
    out={}
    for name,n,vol,count in [('baja',10,8,5),('media',25,8,5),('alta',50,8,5),('volumen',30,2,5),('insuficiente',30,2,2)]:
        rows=[dict(r,fecha_prometida='2026-11-27') for r in pool[:n]];fleet=[dict(vehiculo_id=1000+j,placa=f'SIM-{j+1}',capacidad_kg=500+250*(j%2),capacidad_m3=vol*(1+.5*(j%2))) for j in range(count)];r=plan(a,dict(salida='2026-11-27T08:00',trafico='MODERADO',escenario=name),(rows,fleet));out[name]=r
    return out
if __name__=='__main__':
    a=Analitica(BaseDatos('sqlite:///ripley_demo.db'));r=a.train();v=evaluar(a);s=escenarios(a);Path('evidencias/validacion.json').write_text(json.dumps(dict(entrenamiento=r,validacion=v,escenarios=s),ensure_ascii=False,indent=2,default=str));print(json.dumps(v));print([(k,[(x,z[x]['asignados'],z[x]['camiones'],z[x]['km']) for x in ('referencia','fifo_rutas','modelo')]) for k,z in s.items()])
