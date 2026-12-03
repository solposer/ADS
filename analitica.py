"""Lab 10: históricos dummy reproducibles, evaluación temporal y decisiones persistidas."""
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
from collections import Counter, defaultdict
from math import radians, sin, cos, asin, sqrt
from random import Random
from threading import RLock
import json, uuid
import numpy as np
from sqlalchemy import text, Table, Column, Integer, String, Text, MetaData
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix, roc_auc_score, mean_absolute_error, mean_squared_error
from insumos_historicos import T_INS
from hashlib import sha256

DEPOT=(-12.218,-76.942) # ubicación referencial, no dirección real de Ripley
PREFIX='L10-DUMMY-'
SEED=1092026
TRAIN_END='2025-01-01'
TEST_END='2026-01-01'
LOCK=RLock()
meta=MetaData()
RUN=Table('ejecucion_analitica',meta,Column('ejecucion_id',String(36),primary_key=True),Column('fecha_hora',String(19),nullable=False),Column('origen',String(60),nullable=False),Column('metricas_json',Text,nullable=False))
REC=Table('recomendacion_analitica',meta,Column('recomendacion_id',Integer,primary_key=True,autoincrement=True),Column('ejecucion_id',String(36),nullable=False),Column('fecha_hora',String(19),nullable=False),Column('herramienta',String(30),nullable=False),Column('referencia',String(80),nullable=False),Column('entrada_json',Text,nullable=False),Column('resultado_json',Text,nullable=False))
def now():return datetime.now(ZoneInfo('America/Lima')).replace(microsecond=0).isoformat(' ')
def ts(x):return x.replace(microsecond=0).isoformat(' ')
def dt(x):return datetime.fromisoformat(str(x))
def km(a,b):
    x,y=map(radians,a);u,v=map(radians,b)
    return 6371*2*asin(min(1,sqrt(sin((u-x)/2)**2+cos(x)*cos(u)*sin((v-y)/2)**2)))*1.25

def seed_history(engine):
    """Añade una cohorte independiente a las tablas DER originales; no borra datos."""
    rng=Random(SEED)
    with LOCK,engine.begin() as c:
        n=c.execute(text("SELECT COUNT(*) FROM pedido WHERE codigo_pedido LIKE 'L10-DUMMY-%'")).scalar()
        if n:return {'pedidos':int(n),'estado':'Histórico ya cargado'}
        def rows(q):return [dict(r) for r in c.execute(text(q)).mappings()]
        def ins(tab,**d):
            return c.execute(text(f"INSERT INTO {tab} ({','.join(d)}) VALUES ({','.join(':'+k for k in d)})"),d).lastrowid
        def cap(tipo,fecha,ref,data):
            d=json.dumps(data,ensure_ascii=False,sort_keys=True)
            c.execute(T_INS.insert().values(tipo=tipo,fecha_evento=ts(fecha),anio=fecha.year,trimestre=(fecha.month-1)//3+1,referencia=str(ref),fuente='Generador dummy Lab10 / semilla 1092026',simulado=1,datos_json=d,capturado_en=now(),huella=sha256((tipo+str(ref)+d).encode()).hexdigest()))
        products=rows('SELECT * FROM producto ORDER BY sku'); vehicles=rows('SELECT * FROM vehiculo ORDER BY vehiculo_id'); staff=rows('SELECT * FROM empleado WHERE activo=1 ORDER BY empleado_id')
        roles={r:[e['empleado_id'] for e in staff if e['rol']==r] for r in ('OPERARIO_PACKING','SUPERVISOR_PACKING','OPERADOR_LOGISTICO','CONDUCTOR')}
        if not products or not vehicles or any(not a for a in roles.values()):raise ValueError('Se requieren catálogos y personal registrado.')
        vehicles=[v for v in vehicles if v['capacidad_kg']>=800 and v['capacidad_m3']>=7]
        if not vehicles:raise ValueError('Se requiere un vehículo de al menos 800 kg y 7 m³.')
        zonas=[('San Borja',-12.09,-77.00),('Surco',-12.14,-76.98),('Miraflores',-12.12,-77.03),('Ate',-12.04,-76.94),('San Miguel',-12.08,-77.09),('Chorrillos',-12.18,-77.02),('Villa El Salvador',-12.21,-76.94),('La Molina',-12.08,-76.93)]
        clients=[]
        for i in range(120):
            z,la,lo=zonas[i%len(zonas)]; la+=rng.uniform(-.014,.014);lo+=rng.uniform(-.014,.014)
            cid=ins('cliente',nombre=f'Cliente dummy L10 {i+1:03}',email=f'lab10dummy{i+1:03}@example.test',telefono=None,fecha_registro='2022-12-01')
            did=ins('direccion_entrega',cliente_id=cid,direccion=f'Domicilio sintético {i+1:03}',distrito=z,latitud=la,longitud=lo,referencia='Dato ficticio Lab10')
            clients.append((cid,did,(la,lo)))
        total=0; nr=0
        for year in range(2023,2027):
          for month in range(1,12 if year==2026 else 13):
            peak=month in (7,11,12); campaign={7:'Fiestas Patrias',11:'Cyber / Black Friday',12:'Navidad'}.get(month,'Regular')
            for j in range(5 if peak else 4):
              day=datetime(year,month,3+j*5,8); nr+=1; v=rng.choice(vehicles); driver=rng.choice(roles['CONDUCTOR']); operator=rng.choice(roles['OPERADOR_LOGISTICO'])
              # 5–9 stops depending on season. Capacity checked before creating any route.
              planned=[]; weight=volume=0
              for cid,did,coord in rng.sample(clients,9 if peak else 7):
                pr=rng.choice(products); w=float(pr['peso_kg']); vol=float(pr['volumen_m3'])
                if weight+w>v['capacidad_kg'] or volume+vol>v['capacidad_m3']:continue
                weight+=w;volume+=vol;planned.append((cid,did,coord,pr))
              if not planned:continue
              points=[DEPOT]+[p[2] for p in planned]+[DEPOT]; dist=sum(km(a,b) for a,b in zip(points,points[1:])); duration=round(dist/26*60+14*len(planned))
              rid=ins('ruta',codigo_ruta=f'{PREFIX}R{nr:04}',vehiculo_id=v['vehiculo_id'],conductor_id=driver,operador_id=operator,fecha_ruta=day.date().isoformat(),estado='FINALIZADA',distancia_estimada_km=round(dist,3),duracion_estimada_min=max(1,duration))
              ins('historial_ruta',ruta_id=rid,fecha_hora=ts(day-timedelta(hours=1)),motivo='PLAN_DUMMY_FIFO',distancia_anterior_km=None,distancia_nueva_km=round(dist,3),operador_id=operator)
              clock=day; prev=DEPOT; traffic_used=[]
              for k,(cid,did,coord,pr) in enumerate(planned,1):
                total+=1; purchase=max(datetime(2023,1,1),day-timedelta(days=rng.randint(2,7))); packing=day-timedelta(days=1,hours=rng.randint(0,2)); packing=packing.replace(hour=rng.choice([8,9,10,15,16,17]),minute=rng.randrange(60))
                failed=rng.random()<(.08+.05*peak); final='NO_CONCRETADO' if failed else 'ENTREGADO'; sku=pr['sku']; serial=f'{PREFIX}SN{total:05}'
                pid=ins('pedido',codigo_pedido=f'{PREFIX}P{total:05}',cliente_id=cid,direccion_id=did,fecha_pedido=purchase.date().isoformat(),canal=rng.choice(['APP','WEB']),estado=final,fecha_prometida=day.date().isoformat())
                detail=ins('detalle_pedido',pedido_id=pid,sku=sku,cantidad=1,precio_unitario=round(rng.uniform(700,3500),2)); unit=ins('unidad_pedido',detalle_id=detail,numero_unidad=1,serie_esperada=serial,estado_validacion='VALIDADA')
                worker=rng.choice(roles['OPERARIO_PACKING']); p=.035+.15*peak+.10*(pr['peso_kg']>=50)+.11*(packing.hour>=15)+.07*(pr['volumen_m3']>=.65)
                error=rng.random()<p; mode='NO_LEIDO' if rng.random()<.6 else 'INCORRECTO'; result=mode if error else 'CORRECTO'; packmin=round(rng.uniform(3,9)+int(error)*rng.uniform(4,18),1)
                val=ins('validacion_packing',unidad_id=unit,operario_id=worker,fecha_hora=ts(packing),metodo='ESCANEO',sku_leido=None if result=='NO_LEIDO' else ('SKU-ERROR' if error else sku),serie_leida=None if result=='NO_LEIDO' else serial,resultado=result)
                endpack=packing+timedelta(minutes=packmin)
                if error:
                    ins('incidencia_packing',validacion_id=val,tipo='CODIGO_ILEGIBLE' if result=='NO_LEIDO' else 'SKU_INCORRECTO',descripcion='Incidencia simulada',estado='RESUELTA',supervisor_id=rng.choice(roles['SUPERVISOR_PACKING']),fecha_resolucion=ts(endpack))
                    ins('validacion_packing',unidad_id=unit,operario_id=worker,fecha_hora=ts(endpack),metodo='IMAGEN' if result=='NO_LEIDO' else 'ESCANEO',sku_leido=sku,serie_leida=serial,resultado='CORRECTO')
                cap('packing_hist',packing,pid,dict(pedido_id=pid,sku=sku,duracion_min=packmin,intentos_escaneo=1+int(error),errores_escaneo=int(error),unidades=1,turno='TARDE' if packing.hour>=15 else 'MAÑANA',campana=campaign))
                traffic=rng.choices(['FLUIDO','MODERADO','ALTO'],[.2,.4,.4] if peak else [.43,.40,.17])[0];traffic_used.append(traffic)
                speed=max(9,rng.gauss({'FLUIDO':39,'MODERADO':25,'ALTO':14}[traffic],4)); d=km(prev,coord)
                # Target = observable arrival, with irreducible noise and seasonal service delay.
                actual=max(3,60*d/speed+5+3*peak+rng.gauss(0,3.8)); arrival=clock+timedelta(minutes=actual); baseline=max(3,60*d/26+5); est=clock+timedelta(minutes=baseline)
                parada=ins('parada_ruta',ruta_id=rid,pedido_id=pid,orden_parada=k,estado='FALLIDA' if failed else 'COMPLETADA',hora_prevista=ts(est))
                gps=ins('posicion_gps',ruta_id=rid,vehiculo_id=v['vehiculo_id'],fecha_hora=ts(clock),latitud=prev[0],longitud=prev[1],velocidad_kmh=round(speed,2),senal='OK')
                ins('pronostico_eta',pedido_id=pid,gps_id=gps,fecha_calculo=ts(clock),hora_estimada=ts(est),tipo='INICIAL',trafico=traffic)
                near=arrival-timedelta(minutes=1); nearcoord=(coord[0]+.0003,coord[1]+.0003)
                ngps=ins('posicion_gps',ruta_id=rid,vehiculo_id=v['vehiculo_id'],fecha_hora=ts(near),latitud=nearcoord[0],longitud=nearcoord[1],velocidad_kmh=5,senal='OK')
                prox=ins('evento_proximidad',pedido_id=pid,gps_id=ngps,fecha_hora=ts(near),radio_m=500,distancia_m=round(km(nearcoord,coord)*1000/1.25,1))
                ins('notificacion',pedido_id=pid,cliente_id=cid,proximidad_id=prox,tipo='PROXIMIDAD',canal='APP_PUSH',fecha_hora=ts(near),estado_envio='ENVIADA',mensaje='Aviso sintético de proximidad')
                eid=ins('entrega',pedido_id=pid,parada_id=parada,conductor_id=driver,intento=1,hora_real=ts(arrival),resultado='FALLIDA' if failed else 'EXITOSA',motivo_falla='CLIENTE_AUSENTE' if failed else None)
                ins('notificacion',pedido_id=pid,cliente_id=cid,proximidad_id=None,tipo='REPROGRAMACION' if failed else 'ENTREGA_CONFIRMADA',canal='APP_PUSH',fecha_hora=ts(arrival),estado_envio='ENVIADA',mensaje='Resultado sintético de entrega')
                if failed:ins('reprogramacion',entrega_id=eid,pedido_id=pid,nueva_fecha=(arrival+timedelta(days=1)).date().isoformat(),motivo='CLIENTE_AUSENTE',estado='PENDIENTE')
                service=round(rng.uniform(8,18),1)
                cap('entrega_hist',arrival,pid,dict(pedido_id=pid,hora_real_llegada=ts(arrival),demora_min=max(0,round(actual-baseline,2)),cliente_presente=int(not failed),resultado='FALLIDA' if failed else 'EXITOSA',preaviso_min=1,tiempo_servicio_min=service,campana=campaign))
                for old,new,t,origin,emp in [(None,'EN_PACKING',packing,'PACKING',worker),('EN_PACKING','VALIDADO',endpack,'PACKING',worker),('VALIDADO','RUTA_ASIGNADA',day-timedelta(minutes=30),'RUTEO',operator),('RUTA_ASIGNADA','EN_RUTA',day,'TRANSPORTISTA',driver),('EN_RUTA','EN_DOMICILIO',arrival,'TRANSPORTISTA',driver),('EN_DOMICILIO',final,arrival,'TRANSPORTISTA',driver)]:ins('historial_estado',pedido_id=pid,empleado_id=emp,estado_anterior=old,estado_nuevo=new,fecha_hora=ts(t),origen=origin)
                clock=arrival+timedelta(minutes=service);prev=coord
              actual_dist=round(dist*rng.uniform(1.0,1.07),2); realdur=round((clock-day).total_seconds()/60+km(prev,DEPOT)/26*60,1);fuel=round(actual_dist*.16,2)
              cap('ruteo_hist',day,rid,dict(ruta_id=rid,distancia_real_km=actual_dist,duracion_real_min=realdur,combustible_l=fuel,costo_soles=round(fuel*5.2+realdur*.55,2),congestion=Counter(traffic_used).most_common(1)[0][0],pedidos_atendidos=len(planned),campana=campaign))
        return {'pedidos':total,'rutas':nr,'estado':'Histórico dummy cargado'}

# SQL joins use the prior DER; features never use the outcome (or post-event data).
PACK_SQL="""SELECT p.pedido_id,p.codigo_pedido,p.fecha_prometida, v.fecha_hora, v.unidad_id,pr.categoria,pr.peso_kg,pr.volumen_m3,v.operario_id,v.resultado FROM validacion_packing v JOIN unidad_pedido u ON u.unidad_id=v.unidad_id JOIN detalle_pedido d ON d.detalle_id=u.detalle_id JOIN producto pr ON pr.sku=d.sku JOIN pedido p ON p.pedido_id=d.pedido_id WHERE p.codigo_pedido LIKE 'L10-DUMMY-%' AND v.validacion_id=(SELECT MIN(x.validacion_id) FROM validacion_packing x WHERE x.unidad_id=u.unidad_id) ORDER BY v.fecha_hora"""
ETA_SQL="""SELECT p.pedido_id,p.codigo_pedido,e.fecha_calculo,e.hora_estimada,e.trafico,g.velocidad_kmh,g.latitud,g.longitud,d.latitud AS dest_lat,d.longitud AS dest_lon,en.hora_real FROM pronostico_eta e JOIN pedido p ON p.pedido_id=e.pedido_id JOIN direccion_entrega d ON d.direccion_id=p.direccion_id JOIN posicion_gps g ON g.gps_id=e.gps_id JOIN entrega en ON en.pedido_id=p.pedido_id AND en.intento=1 WHERE p.codigo_pedido LIKE 'L10-DUMMY-%' AND e.tipo='INICIAL' AND g.senal='OK' ORDER BY e.fecha_calculo"""
def pack_features(r):
    d=dt(r['fecha_hora']);return [float(r['peso_kg']),float(r['volumen_m3']),d.hour,d.month,int(d.month in (7,11,12)),str(r['categoria'])]
def eta_features(r):
    d=dt(r['fecha_calculo']);return [km((r['latitud'],r['longitud']),(r['dest_lat'],r['dest_lon'])),float(r['velocidad_kmh']),d.hour,d.month,int(d.month in (7,11,12)),r['trafico']]
def pipeline(est):return Pipeline([('pre',ColumnTransformer([('cat',OneHotEncoder(handle_unknown='ignore'),[5]),('num','passthrough',[0,1,2,3,4])])),('modelo',est)])
def mae(y,p):return round(float(mean_absolute_error(y,p)),3)
def cls(y,p,proba):return dict(accuracy=round(accuracy_score(y,p),4),precision=round(precision_score(y,p,zero_division=0),4),recall=round(recall_score(y,p,zero_division=0),4),f1=round(f1_score(y,p,zero_division=0),4),auc=round(roc_auc_score(y,proba),4) if len(set(y))==2 else None,matriz=confusion_matrix(y,p,labels=[0,1]).tolist())
def reg(y,p):return dict(mae=mae(y,p),rmse=round(sqrt(mean_squared_error(y,p)),3),dentro_10=round(float(np.mean(np.abs(np.array(y)-p)<=10)),4))
def quarter(s):d=dt(s);return f'{d.year}-T{(d.month-1)//3+1}'

def optimize(points):
    """Held–Karp exacto para un vehículo, retorno al depósito, <=12 paradas."""
    n=len(points)
    if not 1<=n<=12:raise ValueError('La optimización exacta admite entre 1 y 12 paradas.')
    p=[DEPOT]+points; m=[[km(a,b) for b in p] for a in p]
    dp={(1<<i,i):(m[0][i+1],-1) for i in range(n)}
    for mask in range(1,1<<n):
      for j in range(n):
        if not mask&(1<<j) or mask==(1<<j):continue
        rem=mask^(1<<j);dp[mask,j]=min((dp[rem,i][0]+m[i+1][j+1],i) for i in range(n) if rem&(1<<i))
    mask=(1<<n)-1;best,j=min((dp[mask,i][0]+m[i+1][0],i) for i in range(n));order=[]
    while j!=-1:order.append(j);prev=dp[mask,j][1];mask^=1<<j;j=prev
    base=sum(m[i][i+1] for i in range(n))+m[n][0]
    return base,best,order[::-1]

class Analitica:
 def __init__(self,bd):self.bd=bd;meta.create_all(bd.engine);self.models=None;self.report=None
 def train(self):
    with LOCK:
      pack=self.bd.varios(PACK_SQL);eta=self.bd.varios(ETA_SQL)
      if not pack or not eta:raise ValueError('Cargue primero los históricos dummy.')
      def split(rows,key,feat,target):
        tr=[r for r in rows if str(r[key])[:10]<TRAIN_END];te=[r for r in rows if TRAIN_END<=str(r[key])[:10]<TEST_END]
        if not tr or not te:raise ValueError('Se necesitan datos 2023–2024 y prueba 2025.')
        return tr,te,[feat(r) for r in tr],[feat(r) for r in te],[target(r) for r in tr],[target(r) for r in te]
      ptrain,ptest,px,pt,py,pty=split(pack,'fecha_hora',pack_features,lambda r:int(r['resultado']!='CORRECTO'))
      etrain,etest,ex,et,ey,ety=split(eta,'fecha_calculo',eta_features,lambda r:(dt(r['hora_real'])-dt(r['fecha_calculo'])).total_seconds()/60)
      pc=pipeline(RandomForestClassifier(n_estimators=100,min_samples_leaf=12,class_weight='balanced',random_state=SEED,n_jobs=1));pc.fit(px,py)
      ep=pipeline(RandomForestRegressor(n_estimators=100,min_samples_leaf=5,random_state=SEED,n_jobs=1));ep.fit(ex,ey)
      pp=pc.predict_proba(pt)[:,1];pred=(pp>=.5).astype(int); basep=np.full(len(pty),np.mean(py)); bpred=(basep>=.5).astype(int)
      eout=ep.predict(et); eb=[(dt(r['hora_estimada'])-dt(r['fecha_calculo'])).total_seconds()/60 for r in etest]
      q=[];routes=self.routes(); rmetrics=[]
      for r in routes:
        if r['codigo_ruta'].startswith(PREFIX):
          z=self.route_result(r['ruta_id']);rmetrics.append((quarter(r['fecha_ruta']),z))
      for year in range(2023,2027):
       for t in range(1,5):
        k=f'{year}-T{t}'; idx=[i for i,r in enumerate(ptest) if quarter(r['fecha_hora'])==k];ix=[i for i,r in enumerate(etest) if quarter(r['fecha_calculo'])==k]; rr=[x for a,x in rmetrics if a==k]; base=sum(x['base_km'] for x in rr); opt=sum(x['opt_km'] for x in rr)
        q.append(dict(periodo=k,pedidos=sum(quarter(r['fecha_calculo'])==k for r in eta),incidencias=sum(r['resultado']!='CORRECTO' for r in pack if quarter(r['fecha_hora'])==k),rutas=len(rr),base_km=round(base,2),opt_km=round(opt,2),ahorro_pct=round(100*(base-opt)/base,2) if base else None,packing_f1=round(f1_score(np.array(pty)[idx],pred[idx],zero_division=0),4) if idx else None,eta_mae=mae(np.array(ety)[ix],eout[ix]) if ix else None,eta_base_mae=mae(np.array(ety)[ix],np.array(eb)[ix]) if ix else None))
      b=sum(x['base_km'] for k,x in rmetrics);o=sum(x['opt_km'] for k,x in rmetrics)
      rep=dict(origen='DUMMY 2023–noviembre 2026 · semilla 1092026',corte='Entrenamiento 2023–2024; prueba 2025 (sin mezcla aleatoria)',packing=dict(n_train=len(py),n_test=len(pty),positivos_test=sum(pty),modelo=cls(pty,pred,pp),referencia=cls(pty,bpred,basep),umbral=.5),eta=dict(n_train=len(ey),n_test=len(ety),modelo=reg(ety,eout),referencia=reg(ety,eb)),ruteo=dict(rutas=len(rmetrics),base_km=round(b,2),opt_km=round(o,2),ahorro_pct=round(100*(b-o)/b,2),violaciones=sum(not x['factible'] for _,x in rmetrics)),trimestres=q)
      run=str(uuid.uuid4()); rep['ejecucion_id']=run;rep['fecha_hora']=now()
      with self.bd.engine.begin() as c:c.execute(RUN.insert().values(ejecucion_id=run,fecha_hora=rep['fecha_hora'],origen='DUMMY 2023–noviembre 2026',metricas_json=json.dumps(rep,ensure_ascii=False)))
      self.models=(pc,ep);self.report=rep;return rep
 def routes(self):return self.bd.varios("SELECT ruta_id,codigo_ruta,fecha_ruta,estado FROM ruta ORDER BY fecha_ruta DESC,ruta_id DESC")
 def route_result(self,rid):
    r=self.bd.uno('SELECT r.*,v.capacidad_kg,v.capacidad_m3 FROM ruta r JOIN vehiculo v ON v.vehiculo_id=r.vehiculo_id WHERE r.ruta_id=:id',{'id':rid})
    if not r:raise ValueError('Ruta inexistente.')
    rows=self.bd.varios('''SELECT par.pedido_id,p.codigo_pedido,par.orden_parada,d.latitud,d.longitud,d.distrito,(SELECT SUM(dp.cantidad*pr.peso_kg) FROM detalle_pedido dp JOIN producto pr ON pr.sku=dp.sku WHERE dp.pedido_id=p.pedido_id) AS peso,(SELECT SUM(dp.cantidad*pr.volumen_m3) FROM detalle_pedido dp JOIN producto pr ON pr.sku=dp.sku WHERE dp.pedido_id=p.pedido_id) AS volumen FROM parada_ruta par JOIN pedido p ON p.pedido_id=par.pedido_id JOIN direccion_entrega d ON d.direccion_id=p.direccion_id WHERE par.ruta_id=:id ORDER BY par.orden_parada''',{'id':rid})
    if not rows or any(x['peso'] is None or x['volumen'] is None for x in rows):raise ValueError('Faltan pedidos o datos de carga.')
    w=sum(x['peso'] for x in rows);v=sum(x['volumen'] for x in rows);base,best,order=optimize([(x['latitud'],x['longitud']) for x in rows]); feas=w<=r['capacidad_kg'] and v<=r['capacidad_m3']
    return dict(ruta_id=rid,codigo=r['codigo_ruta'],estado=r['estado'],paradas=len(rows),peso_kg=round(w,2),capacidad_kg=r['capacidad_kg'],volumen_m3=round(v,3),capacidad_m3=r['capacidad_m3'],factible=bool(feas),base_km=round(base,4),opt_km=round(best,4),ahorro_pct=round(100*(base-best)/base,2) if base else 0,orden_actual=[x['codigo_pedido'] for x in rows],orden_recomendado=[rows[i]['codigo_pedido'] for i in order],recomendacion=('Secuencia candidata para revisar; no modifica ruta ni cita. ' if feas else 'No asignar: carga excedida. ')+'Distancia aproximada, sin ventanas horarias ni tráfico vial real.')
 def options(self):
    return dict(rutas=self.routes(),packing=self.bd.varios("SELECT u.unidad_id,p.codigo_pedido,d.sku FROM unidad_pedido u JOIN detalle_pedido d ON d.detalle_id=u.detalle_id JOIN pedido p ON p.pedido_id=d.pedido_id WHERE u.estado_validacion IN ('PENDIENTE','BLOQUEADA') ORDER BY u.unidad_id LIMIT 100"),eta=self.bd.varios("SELECT DISTINCT p.pedido_id,p.codigo_pedido FROM pedido p JOIN parada_ruta pa ON pa.pedido_id=p.pedido_id JOIN ruta r ON r.ruta_id=pa.ruta_id WHERE p.estado='EN_RUTA' AND r.estado='EN_CURSO' AND pa.estado IN ('PENDIENTE','EN_CAMINO') AND pa.orden_parada=(SELECT MIN(x.orden_parada) FROM parada_ruta x WHERE x.ruta_id=r.ruta_id AND x.estado IN ('PENDIENTE','EN_CAMINO')) AND EXISTS (SELECT 1 FROM posicion_gps g WHERE g.ruta_id=r.ruta_id AND g.senal='OK' AND g.velocidad_kmh IS NOT NULL) ORDER BY p.pedido_id LIMIT 100"))
 def decide(self,kind,ref,body):
    if not self.models or not self.report:self.train()
    if kind=='ruteo':entrada={'ruta_id':ref};out=self.route_result(ref)
    elif kind=='packing':
      r=self.bd.uno('''SELECT u.unidad_id,p.codigo_pedido,pr.categoria,pr.peso_kg,pr.volumen_m3 FROM unidad_pedido u JOIN detalle_pedido d ON d.detalle_id=u.detalle_id JOIN producto pr ON pr.sku=d.sku JOIN pedido p ON p.pedido_id=d.pedido_id WHERE u.unidad_id=:id''',{'id':ref});
      if not r:raise ValueError('Unidad inexistente.')
      hour=int(body.get('hora',9)); month=int(body.get('mes',11));
      if not 0<=hour<=23 or not 1<=month<=12:raise ValueError('Hora o mes inválido.')
      r['fecha_hora']=f'2026-{month:02}-01 {hour:02}:00:00';entrada=r;prob=float(self.models[0].predict_proba([pack_features(r)])[0,1]);out=dict(pedido=r['codigo_pedido'],riesgo_pct=round(prob*100,2),prioridad='ALTA' if prob>=.5 else 'NORMAL',recomendacion='Priorizar verificación visual / lector antes de sellar.' if prob>=.5 else 'Mantener validación estándar obligatoria.');
    elif kind=='eta':
      r=self.bd.uno('''SELECT p.pedido_id,p.codigo_pedido,d.latitud AS dest_lat,d.longitud AS dest_lon,g.latitud,g.longitud,g.velocidad_kmh,g.fecha_hora AS fecha_calculo FROM pedido p JOIN direccion_entrega d ON d.direccion_id=p.direccion_id JOIN parada_ruta pa ON pa.pedido_id=p.pedido_id JOIN ruta r ON r.ruta_id=pa.ruta_id JOIN posicion_gps g ON g.ruta_id=pa.ruta_id WHERE p.pedido_id=:id AND p.estado='EN_RUTA' AND r.estado='EN_CURSO' AND pa.estado IN ('PENDIENTE','EN_CAMINO') AND pa.orden_parada=(SELECT MIN(x.orden_parada) FROM parada_ruta x WHERE x.ruta_id=r.ruta_id AND x.estado IN ('PENDIENTE','EN_CAMINO')) AND g.senal='OK' AND g.velocidad_kmh IS NOT NULL ORDER BY g.fecha_hora DESC,g.gps_id DESC LIMIT 1''',{'id':ref});
      if not r:raise ValueError('Se necesita una próxima parada activa con posición GPS válida.')
      r['trafico']=body.get('trafico','MODERADO');
      if r['trafico'] not in ('FLUIDO','MODERADO','ALTO'):raise ValueError('Tráfico inválido.')
      entrada=r;mins=float(self.models[1].predict([eta_features(r)])[0]);base=max(3,eta_features(r)[0]/26*60+5);out=dict(pedido=r['codigo_pedido'],fecha_gps=r['fecha_calculo'],eta=ts(dt(r['fecha_calculo'])+timedelta(minutes=mins)),minutos=round(mins,2),referencia_min=round(base,2),diferencia_min=round(mins-base,2),recomendacion='Revisar y comunicar posible demora.' if mins-base>10 else 'Mantener seguimiento; estimación orientativa.');
    else:raise ValueError('Herramienta desconocida.')
    with self.bd.engine.begin() as c:
      rid=c.execute(REC.insert().values(ejecucion_id=self.report['ejecucion_id'],fecha_hora=now(),herramienta=kind,referencia=str(ref),entrada_json=json.dumps(entrada,ensure_ascii=False,default=str),resultado_json=json.dumps(out,ensure_ascii=False,default=str))).lastrowid
    return {**out,'recomendacion_id':rid,'ejecucion_id':self.report['ejecucion_id'],'origen':'Modelo entrenado en datos dummy; recomendación no ejecutada.'}
 def saved(self):
    return self.bd.varios('SELECT recomendacion_id,ejecucion_id,fecha_hora,herramienta,referencia,entrada_json,resultado_json FROM recomendacion_analitica ORDER BY recomendacion_id DESC LIMIT 30')
 def evidence(self):
    return {'cohorte':self.bd.varios("SELECT SUBSTR(r.fecha_ruta,1,4) AS anio,COUNT(*) AS pedidos,COUNT(DISTINCT r.ruta_id) AS rutas FROM parada_ruta pa JOIN ruta r ON r.ruta_id=pa.ruta_id JOIN pedido p ON p.pedido_id=pa.pedido_id WHERE p.codigo_pedido LIKE 'L10-DUMMY-%' GROUP BY SUBSTR(r.fecha_ruta,1,4) ORDER BY anio"), 'ejecuciones':self.bd.uno('SELECT COUNT(*) AS n FROM ejecucion_analitica')['n'], 'recomendaciones':self.bd.uno('SELECT COUNT(*) AS n FROM recomendacion_analitica')['n'], 'por_herramienta':self.bd.varios('SELECT herramienta,COUNT(*) AS n FROM recomendacion_analitica GROUP BY herramienta ORDER BY herramienta')}
 def latest(self):
    x=self.bd.uno("SELECT metricas_json FROM ejecucion_analitica WHERE origen != 'OCR preentrenado' ORDER BY fecha_hora DESC,ejecucion_id DESC LIMIT 1");return json.loads(x['metricas_json']) if x else None
