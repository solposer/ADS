"""Asignación MILP y secuenciación exacta; propuestas, no despacho automático."""
from scipy.optimize import milp, Bounds, LinearConstraint
import numpy as np
from datetime import datetime,timedelta
import json
from analitica import DEPOT, km, optimize, eta_features, now, ts, REC

def plan(a, body, escenario=None):
    if not a.models: a.train()
    traffic=body.get('trafico','MODERADO'); speed={'FLUIDO':39,'MODERADO':25,'ALTO':14}.get(traffic)
    if speed is None: raise ValueError('Tráfico inválido')
    start=datetime.fromisoformat(body.get('salida') or now())
    rows=a.bd.varios("""SELECT p.pedido_id,p.codigo_pedido,p.fecha_prometida,d.latitud,d.longitud, SUM(dp.cantidad*pr.peso_kg) peso,SUM(dp.cantidad*pr.volumen_m3) volumen FROM pedido p JOIN direccion_entrega d ON d.direccion_id=p.direccion_id JOIN detalle_pedido dp ON dp.pedido_id=p.pedido_id JOIN producto pr ON pr.sku=dp.sku WHERE p.estado='VALIDADO' AND NOT EXISTS(SELECT 1 FROM parada_ruta s WHERE s.pedido_id=p.pedido_id) GROUP BY p.pedido_id,p.codigo_pedido,p.fecha_prometida,d.latitud,d.longitud ORDER BY p.fecha_prometida,p.pedido_id""")
    fleet=a.bd.varios("SELECT * FROM vehiculo v WHERE disponible=1 AND NOT EXISTS(SELECT 1 FROM ruta r WHERE r.vehiculo_id=v.vehiculo_id AND r.estado IN ('PLANIFICADA','EN_CURSO')) ORDER BY vehiculo_id")
    if escenario is not None: rows,fleet=escenario
    if not rows or not fleet: raise ValueError('No hay pedidos validados sin ruta o vehículos libres.')
    if len(rows)>100 or len(fleet)>30: raise ValueError('Límite de demostración: 100 pedidos y 30 vehículos.')
    n,m=len(rows),len(fleet); N=n*m+m+n
    w=np.array([float(r['peso']) for r in rows]); v=np.array([float(r['volumen']) for r in rows]); pts=[(r['latitud'],r['longitud']) for r in rows]
    if any(not np.isfinite(x) for p in pts for x in p):raise ValueError('Coordenadas faltantes')
    # Objective: maximize assigned first, then minimize fixed dispatch + radial proxy.
    c=np.zeros(N); c[n*m:n*m+m]=100; c[n*m+m:]=1e6
    for i in range(n):
      for j in range(m):c[i*m+j]=km(DEPOT,pts[i])*.2*(float(fleet[j]['capacidad_kg'])/1000)
    A=[]; lo=[]; hi=[]
    def add(z,l,h):A.append(z);lo.append(l);hi.append(h)
    for i in range(n):
      z=np.zeros(N);z[i*m:(i+1)*m]=1;z[n*m+m+i]=1;add(z,1,1)
    for j,f in enumerate(fleet):
      for vals,cap in [(w,float(f['capacidad_kg'])),(v,float(f['capacidad_m3'])),(np.ones(n),12)]:
        z=np.zeros(N);z[j:n*m:m]=vals;z[n*m+j]=-cap;add(z,-np.inf,0)
    res=milp(c,integrality=np.ones(N),bounds=Bounds(0,1),constraints=LinearConstraint(np.array(A),lo,hi),options={'time_limit':15})
    if res.x is None:raise ValueError('Solver sin solución factible')
    x=np.rint(res.x).astype(int); groups=[[i for i in range(n) if x[i*m+j]] for j in range(m)]
    def summarize(groups,optimized):
      routes=[]; total=0; late=0
      for j,ids in enumerate(groups):
        if not ids:continue
        f=fleet[j]; base,best,order=optimize([pts[i] for i in ids]); seq=[ids[k] for k in order] if optimized else ids
        distance=best if optimized else base; total+=distance; clock=start; prev=DEPOT; stops=[]
        for i in seq:
          r=rows[i]; features=dict(latitud=prev[0],longitud=prev[1],dest_lat=pts[i][0],dest_lon=pts[i][1],velocidad_kmh=speed,fecha_calculo=ts(clock),trafico=traffic)
          minutes=max(3,float(a.models[1].predict([eta_features(features)])[0])); clock+=timedelta(minutes=minutes)
          delayed=clock.date()>datetime.fromisoformat(str(r['fecha_prometida'])).date();late+=int(delayed)
          stops.append(dict(pedido=r['codigo_pedido'],pedido_id=r['pedido_id'],eta=ts(clock),promesa=str(r['fecha_prometida']),atraso_fecha=delayed));clock+=timedelta(minutes=13);prev=pts[i]
        weight=float(w[ids].sum());vol=float(v[ids].sum());assert weight<=float(f['capacidad_kg'])+1e-6 and vol<=float(f['capacidad_m3'])+1e-6
        routes.append(dict(placa=f['placa'],vehiculo_id=f['vehiculo_id'],kg=round(weight,2),m3=round(vol,3),uso_kg=round(100*weight/float(f['capacidad_kg']),2),uso_m3=round(100*vol/float(f['capacidad_m3']),2),km=round(distance,2),paradas=stops))
      assigned=sum(map(len,groups));return dict(asignados=assigned,camiones=len(routes),km=round(total,2),km_pedido=round(total/assigned,2) if assigned else None,costo_estimado=round(100*len(routes)+2*total,2),atrasos_fecha=late,rutas=routes)
    fifo=[[] for f in fleet]
    for i in range(n):
      for j,f in enumerate(fleet):
        g=fifo[j]
        if len(g)<12 and w[g].sum()+w[i]<=float(f['capacidad_kg']) and v[g].sum()+v[i]<=float(f['capacidad_m3']):g.append(i);break
    result=dict(modelo=summarize(groups,True),referencia=summarize(fifo,False),fifo_rutas=summarize(fifo,True),total=n,no_asignados=[rows[i]['codigo_pedido'] for i in range(n) if x[n*m+m+i]],solver=str(res.message),optimalidad_asignacion=res.status==0,brecha=getattr(res,'mip_gap',None),supuestos='Costo ilustrativo S/100 por vehículo + S/2/km; MILP usa proxy radial, no óptimo global de rutas. ETA encadenado con 13 min de servicio; sin tráfico vial real ni ventanas horarias.',salida=ts(start),trafico=traffic)
    with a.bd.engine.begin() as conn:
      rid=conn.execute(REC.insert().values(ejecucion_id=a.report['ejecucion_id'],fecha_hora=now(),herramienta='asignacion',referencia=body.get('escenario','lote validado') if escenario is not None else 'lote validado',entrada_json=json.dumps(dict(pedidos=rows,vehiculos=fleet,salida=ts(start),trafico=traffic),default=str),resultado_json=json.dumps(result,default=str))).lastrowid
    return dict(result,recomendacion_id=rid)
