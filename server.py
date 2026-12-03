"""Ripley Perú · Laboratorio 09.
Aplicación de gestión/consultas/dashboards sobre las 20 tablas del Laboratorio 08.
Servidor local de desarrollo (127.0.0.1), no desplegar públicamente sin autenticación.
"""
from __future__ import annotations
import json
import os
import re
import sqlite3
import threading
from collections import defaultdict
from datetime import datetime, date
from zoneinfo import ZoneInfo
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from insumos_historicos import AlmacenInsumos, InsumoInvalido
from analitica import Analitica, seed_history
from planificacion import plan
from ripley_lab08.servicios import (BaseDatos, RepositorioRipley, ServicioPacking,
                                   ServicioRuteo, ServicioEntrega, ReglaNegocioError)

ROOT=Path(__file__).resolve().parent

# El esquema es una lista fija; nunca se usa el nombre de tabla suministrado por el cliente sin validarlo.
RECURSOS={
 'clientes': {'tabla':'cliente','pk':'cliente_id','campos':{
   'nombre':('texto',120,True),'email':('correo',255,True),
   'telefono':('texto',40,False),'fecha_registro':('fecha',20,True)},
   'buscar':['nombre','email','telefono'],'filtros':[],'titulo':'Clientes'},
 'productos': {'tabla':'producto','pk':'sku','campos':{
   'sku':('codigo',50,True),'nombre':('texto',160,True),'marca':('texto',100,True),
   'modelo':('texto',100,True),'categoria':('texto',80,True),
   'peso_kg':('positivo',0,True),'volumen_m3':('positivo',0,True)},
   'buscar':['sku','nombre','marca','modelo','categoria'],'filtros':['categoria'],'titulo':'Productos'},
 'vehiculos': {'tabla':'vehiculo','pk':'vehiculo_id','campos':{
   'placa':('codigo',20,True),'tipo':('texto',90,True),'capacidad_kg':('positivo',0,True),
   'capacidad_m3':('positivo',0,True),'disponible':('booleano',0,True)},
   'buscar':['placa','tipo'],'filtros':['disponible'],'titulo':'Vehículos'},
 'empleados': {'tabla':'empleado','pk':'empleado_id','campos':{
   'nombre':('texto',120,True),'rol':('enum',('OPERARIO_PACKING','SUPERVISOR_PACKING','OPERADOR_LOGISTICO','CONDUCTOR'),True),
   'turno':('texto',40,False),'activo':('booleano',0,True)},
   'buscar':['nombre','rol','turno'],'filtros':['rol','activo'],'titulo':'Personal'}
}
CONSULTAS={
 'pedidos': {
   'sql':'''SELECT p.pedido_id AS id,p.codigo_pedido AS codigo,c.nombre AS cliente,
           d.distrito, p.canal,p.estado,p.fecha_pedido,p.fecha_prometida
           FROM pedido p JOIN cliente c ON c.cliente_id=p.cliente_id
           JOIN direccion_entrega d ON d.direccion_id=p.direccion_id''',
   'busca':['p.codigo_pedido','c.nombre','d.distrito'], 'filtros':{'estado':'p.estado','canal':'p.canal'},
   'orden':'p.pedido_id DESC', 'pk':'id'},
 'packing': {
   'sql':'''SELECT u.unidad_id AS id,p.codigo_pedido AS pedido,pr.nombre AS producto,
           p.fecha_pedido,d.sku, u.serie_esperada AS serie,u.estado_validacion AS estado,
           (SELECT COUNT(*) FROM validacion_packing v WHERE v.unidad_id=u.unidad_id) AS escaneos
           FROM unidad_pedido u JOIN detalle_pedido d ON d.detalle_id=u.detalle_id
           JOIN producto pr ON pr.sku=d.sku JOIN pedido p ON p.pedido_id=d.pedido_id''',
   'busca':['p.codigo_pedido','pr.nombre','d.sku','u.serie_esperada'],
   'filtros':{'estado':'u.estado_validacion'},'orden':'u.unidad_id DESC','pk':'id'},
 'incidencias': {
   'sql':'''SELECT i.incidencia_id AS id,p.codigo_pedido AS pedido, i.tipo,
           v.fecha_hora,i.estado,i.descripcion,i.fecha_resolucion, v.unidad_id
           FROM incidencia_packing i JOIN validacion_packing v ON v.validacion_id=i.validacion_id
           JOIN unidad_pedido u ON u.unidad_id=v.unidad_id
           JOIN detalle_pedido d ON d.detalle_id=u.detalle_id
           JOIN pedido p ON p.pedido_id=d.pedido_id''',
   'busca':['p.codigo_pedido','i.tipo','i.descripcion'], 'filtros':{'estado':'i.estado'},
   'orden':'i.incidencia_id DESC','pk':'id'},
 'rutas': {
   'sql':'''SELECT r.ruta_id AS id,r.codigo_ruta AS ruta,v.placa AS vehiculo,
           e.nombre AS conductor,r.fecha_ruta,r.estado,
           r.distancia_estimada_km AS distancia_km,
           (SELECT COUNT(*) FROM parada_ruta pr WHERE pr.ruta_id=r.ruta_id) AS paradas
           FROM ruta r JOIN vehiculo v ON v.vehiculo_id=r.vehiculo_id
           JOIN empleado e ON e.empleado_id=r.conductor_id''',
   'busca':['r.codigo_ruta','v.placa','e.nombre'], 'filtros':{'estado':'r.estado'},
   'orden':'r.ruta_id DESC','pk':'id'},
 'entregas': {
   'sql':'''SELECT e.entrega_id AS id,p.codigo_pedido AS pedido,c.nombre AS cliente,
           e.intento,e.hora_real,e.resultado,e.motivo_falla AS motivo,
           e.conductor_id
           FROM entrega e JOIN pedido p ON p.pedido_id=e.pedido_id
           JOIN cliente c ON c.cliente_id=p.cliente_id''',
   'busca':['p.codigo_pedido','c.nombre','e.motivo_falla'],
   'filtros':{'resultado':'e.resultado'},'orden':'e.entrega_id DESC','pk':'id'},
 'notificaciones': {
   'sql':'''SELECT n.notificacion_id AS id,p.codigo_pedido AS pedido,
           c.nombre AS cliente,n.tipo,n.canal,n.estado_envio AS estado,
           n.fecha_hora AS fecha,n.mensaje
           FROM notificacion n JOIN pedido p ON p.pedido_id=n.pedido_id
           JOIN cliente c ON c.cliente_id=n.cliente_id''',
   'busca':['p.codigo_pedido','c.nombre','n.mensaje','n.tipo'],
   'filtros':{'estado':'n.estado_envio','tipo':'n.tipo'},'orden':'n.notificacion_id DESC','pk':'id'}
}

# Filtros temporales por fecha del registro (packing: fecha del pedido asociado).
FECHAS_CONSULTA={'pedidos':'p.fecha_pedido','packing':'p.fecha_pedido','incidencias':'v.fecha_hora','rutas':'r.fecha_ruta','entregas':'e.hora_real','notificaciones':'n.fecha_hora'}
def periodo(params):
    from datetime import date
    y=params.get('anio',''); q=params.get('trimestre',''); m=params.get('mes','')
    if m:
        if not re.fullmatch(r'20\d\d-(0[1-9]|1[0-2])',m): raise EntradaInvalida('Mes inválido')
        yy,mm=map(int,m.split('-')); return m+'-01',date(yy+(mm==12),mm%12+1,1).isoformat()
    if not y:
        if q: raise EntradaInvalida('Seleccione año para filtrar trimestre')
        return None
    if not re.fullmatch(r'20\d\d',y) or q not in ('','1','2','3','4'): raise EntradaInvalida('Período inválido')
    yy=int(y); mm=(int(q)-1)*3+1 if q else 1; end=mm+3 if q else 13
    return date(yy,mm,1).isoformat(),date(yy+(end==13),1 if end==13 else end,1).isoformat()

class EntradaInvalida(ValueError):pass

def validar_campo(campo, tipo, valor, longitud, obligatorio):
    if valor is None or (isinstance(valor,str) and not valor.strip()):
        if obligatorio:raise EntradaInvalida(f'{campo}: campo obligatorio.')
        return None
    if tipo in ('texto','correo','codigo','fecha','enum'):
        if not isinstance(valor,str):raise EntradaInvalida(f'{campo}: debe ser texto.')
        valor=valor.strip()
        if tipo=='enum':
            if valor not in longitud:raise EntradaInvalida(f'{campo}: valor no permitido.')
        elif len(valor)>longitud:raise EntradaInvalida(f'{campo}: máximo {longitud} caracteres.')
        if tipo=='correo' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',valor):
            raise EntradaInvalida(f'{campo}: correo inválido.')
        if tipo=='codigo' and not re.fullmatch(r'[A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ._\-/]+',valor):
            raise EntradaInvalida(f'{campo}: solo letras, números, guiones, puntos, barras y guion bajo.')
        if tipo=='fecha':
            try:date.fromisoformat(valor)
            except ValueError:raise EntradaInvalida(f'{campo}: use formato AAAA-MM-DD.')
        if campo in ('sku','placa'):valor=valor.upper()
        return valor
    if tipo=='positivo':
        try:
            x=float(valor)
            if x<=0 or x>1_000_000:raise ValueError()
            return round(x,4)
        except (TypeError,ValueError):raise EntradaInvalida(f'{campo}: debe ser positivo y válido.')
    if tipo=='booleano':
        if valor in (1,0,True,False,'1','0'):return int(valor)
        raise EntradaInvalida(f'{campo}: use 1 (sí) o 0 (no).')
    raise EntradaInvalida('Tipo de campo desconocido.')

def normalizar(datos,meta,update=False):
    if not isinstance(datos,dict):raise EntradaInvalida('El cuerpo debe contener un objeto JSON.')
    allowed=meta['campos']
    invalidos=set(datos)-set(allowed)
    if invalidos:raise EntradaInvalida(f'Campos no permitidos: {", ".join(sorted(invalidos))}.')
    if not update and set(allowed)-set(datos):
        # Los campos opcionales se aceptan vacíos; no se omiten los obligatorios.
        for k,(t,l,req) in allowed.items():
            if req and k not in datos:raise EntradaInvalida(f'{k}: campo obligatorio.')
    if not datos:raise EntradaInvalida('No se enviaron cambios.')
    return {k:validar_campo(k,*allowed[k][:1],datos[k],*allowed[k][1:]) for k in datos}

class Aplicacion:
    def __init__(self, db_url:str):
        self.url=db_url
        self.bd=BaseDatos(db_url)
        if db_url.startswith('sqlite:'):
            @event.listens_for(self.bd.engine,'connect')
            def sqlite_fk(conn, record):
                conn.execute('PRAGMA foreign_keys=ON')
        self.repo=RepositorioRipley(self.bd)
        self.packing=ServicioPacking(self.repo)
        self.ruteo=ServicioRuteo(self.repo)
        self.entrega=ServicioEntrega(self.repo)
        n=self.bd.uno("SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_schema=DATABASE()") if not db_url.startswith('sqlite:') else self.bd.uno("SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        if not n or n['n']<20:raise RuntimeError('La BD debe contener las 20 tablas del proyecto, detectadas: '+str(n))
        self.modo='DEMO · SQLite' if db_url.startswith('sqlite:') else 'MYSQL · Conectado'
        self.insumos=AlmacenInsumos(self.bd.engine,es_demo=db_url.startswith('sqlite:'))
        self.analitica=Analitica(self.bd)

    def list_catalogo(self,nombre,params):
        meta=RECURSOS.get(nombre)
        if not meta:raise EntradaInvalida('Catálogo desconocido.')
        t=meta['tabla'];bind={};conds=[];q=params.get('q','').strip()
        if len(q)>100:raise EntradaInvalida('Búsqueda demasiado larga.')
        if q:
            bind['q']='%'+q+'%'
            conds.append('('+ ' OR '.join(f'CAST({col} AS CHAR) LIKE :q' for col in meta['buscar'])+')')
        for f in meta['filtros']:
            if params.get(f) not in (None,''):
                val=params[f]
                if f in ('disponible','activo') and val not in ('0','1'):raise EntradaInvalida('Filtro inválido.')
                bind[f]=val; conds.append(f'{f}=:{f}')
        where=' WHERE '+' AND '.join(conds) if conds else ''
        n=self.bd.uno(f'SELECT COUNT(*) AS n FROM {t}{where}',bind)['n']
        limit=50;pg=max(1,min(int(params.get('pagina',1)),1000));bind['limit']=limit;bind['offset']=(pg-1)*limit
        rows=self.bd.varios(f'SELECT * FROM {t}{where} ORDER BY {meta["pk"]} DESC LIMIT :limit OFFSET :offset',bind)
        return {'rows':rows,'total':n,'pagina':pg,'limite':limit,'pk':meta['pk'],'titulo':meta['titulo']}

    def gestionar(self,nombre,metodo,rowid,datos):
        meta=RECURSOS.get(nombre)
        if not meta:raise EntradaInvalida('Recurso inválido.')
        tabla=meta['tabla'];pk=meta['pk'];
        if metodo=='POST':
            valores=normalizar(datos,meta)
            keys=list(valores)
            ins=f'INSERT INTO {tabla} ({", ".join(keys)}) VALUES ({", ".join(":"+k for k in keys)})'
            with self.bd.engine.begin() as cn:
                result=cn.execute(text(ins),valores)
                nuevo=valores[pk] if pk in valores else result.lastrowid
            return {'id':nuevo,'creado':True}
        if rowid is None or not str(rowid):raise EntradaInvalida('Identificador obligatorio.')
        if pk!='sku':
            try:rowid=int(rowid)
            except ValueError:raise EntradaInvalida('ID inválido.')
        if metodo=='PUT':
            cambios=normalizar(datos,meta,True)
            if pk in cambios:raise EntradaInvalida('La clave primaria no se puede modificar.')
            with self.bd.engine.begin() as cn:
                existe=cn.execute(text(f'SELECT {pk} FROM {tabla} WHERE {pk}=:id'),{'id':rowid}).first()
                if not existe:raise EntradaInvalida('Registro no encontrado.')
                cambios['id']=rowid
                clauses=', '.join(f'{k}=:{k}' for k in cambios if k!='id')
                cn.execute(text(f'UPDATE {tabla} SET {clauses} WHERE {pk}=:id'),cambios)
            return {'id':rowid,'actualizado':True}
        if metodo=='DELETE':
            with self.bd.engine.begin() as cn:
                res=cn.execute(text(f'DELETE FROM {tabla} WHERE {pk}=:id'),{'id':rowid})
                if not res.rowcount:raise EntradaInvalida('Registro no encontrado.')
            return {'id':rowid,'eliminado':True}
        raise EntradaInvalida('Operación no admitida.')

    def consultar(self,tipo,params):
        meta=CONSULTAS.get(tipo)
        if not meta:raise EntradaInvalida('Consulta desconocida.')
        bind={};conds=[];q=params.get('q','').strip()
        if len(q)>100:raise EntradaInvalida('Búsqueda demasiado larga.')
        if q:
            bind['q']='%'+q+'%'
            conds.append('('+' OR '.join(f'{c} LIKE :q' for c in meta['busca'])+')')
        for clave,col in meta['filtros'].items():
            val=params.get(clave,'')
            if val:
                if len(val)>40:raise EntradaInvalida('Filtro inválido.')
                conds.append(f'{col}=:{clave}');bind[clave]=val
        rango=periodo(params)
        if rango:
            col=FECHAS_CONSULTA[tipo];conds.append(f'{col}>=:desde AND {col}<:hasta');bind.update(desde=rango[0],hasta=rango[1])
        where=' WHERE '+' AND '.join(conds) if conds else ''
        total=self.bd.uno(f'SELECT COUNT(*) AS n FROM ({meta["sql"]}{where}) x',bind)['n']
        pg=max(1,min(int(params.get('pagina',1)),1000));bind['limit']=50;bind['offset']=(pg-1)*50
        sql=f'{meta["sql"]}{where} ORDER BY {meta["orden"]} LIMIT :limit OFFSET :offset'
        return {'rows':self.bd.varios(sql,bind),'total':total,'pagina':pg,'limite':50,'pk':'id'}

    def detalle(self,tipo,rowid):
        if tipo=='pedidos':
            obj=self.bd.uno('''SELECT p.*,c.nombre AS cliente,d.direccion,d.distrito,d.latitud,d.longitud
                FROM pedido p JOIN cliente c ON c.cliente_id=p.cliente_id
                JOIN direccion_entrega d ON d.direccion_id=p.direccion_id
                WHERE pedido_id=:id''',{'id':rowid})
            if not obj:raise EntradaInvalida('Pedido no encontrado.')
            return {'principal':obj,
               'productos':self.bd.varios('''SELECT pr.nombre,d.sku,d.cantidad,d.precio_unitario
                   FROM detalle_pedido d JOIN producto pr ON pr.sku=d.sku WHERE d.pedido_id=:id''',{'id':rowid}),
               'historial':self.bd.varios('''SELECT fecha_hora,estado_anterior,estado_nuevo,origen FROM historial_estado
                   WHERE pedido_id=:id ORDER BY historial_id DESC LIMIT 12''',{'id':rowid}),
               'notificaciones':self.bd.varios('''SELECT tipo,estado_envio,fecha_hora,mensaje FROM notificacion
                   WHERE pedido_id=:id ORDER BY notificacion_id DESC LIMIT 8''',{'id':rowid})}
        if tipo=='rutas':
            obj=self.bd.uno('SELECT * FROM ruta WHERE ruta_id=:id',{'id':rowid})
            if not obj:raise EntradaInvalida('Ruta no encontrada.')
            return {'principal':obj,'paradas':self.bd.varios('''SELECT pr.orden_parada,p.codigo_pedido,pr.estado,pr.hora_prevista
                  FROM parada_ruta pr JOIN pedido p ON p.pedido_id=pr.pedido_id
                  WHERE pr.ruta_id=:id ORDER BY pr.orden_parada''',{'id':rowid}),
                  'gps_reciente':self.bd.varios('''SELECT fecha_hora,latitud,longitud,velocidad_kmh,senal
                  FROM posicion_gps WHERE ruta_id=:id ORDER BY gps_id DESC LIMIT 8''',{'id':rowid})}
        tab={'packing':('unidad_pedido','unidad_id'),'incidencias':('incidencia_packing','incidencia_id'),
             'entregas':('entrega','entrega_id'),'notificaciones':('notificacion','notificacion_id')}.get(tipo)
        if not tab:raise EntradaInvalida('Tipo desconocido.')
        obj=self.bd.uno(f'SELECT * FROM {tab[0]} WHERE {tab[1]}=:id',{'id':rowid})
        if not obj:raise EntradaInvalida('Registro no encontrado.')
        return {'principal':obj}

    def dashboard(self,params):
        # El período (mes) controla las métricas a través de la fecha del pedido;
        # las series operativas sin vínculo temporal usan conteos globales del módulo.
        rango=periodo(params);mes=params.get('mes','')
        where=' WHERE p.fecha_pedido>=:desde AND p.fecha_pedido<:hasta' if rango else ''
        bind={'desde':rango[0],'hasta':rango[1]} if rango else {}
        estado=self.bd.varios(f'SELECT p.estado AS nombre,COUNT(*) AS valor FROM pedido p{where} GROUP BY p.estado ORDER BY valor DESC',bind)
        k_total=self.bd.uno(f'SELECT COUNT(*) AS n FROM pedido p{where}',bind)['n']
        k_entregados=sum(int(x['valor']) for x in estado if x['nombre']=='ENTREGADO')
        def filtro(col):return f' WHERE {col}>=:desde AND {col}<:hasta' if rango else ''
        entrega=self.bd.varios('SELECT e.resultado AS nombre,COUNT(*) AS valor FROM entrega e'+filtro('e.hora_real')+' GROUP BY e.resultado',bind)
        unidades=self.bd.varios('SELECT u.estado_validacion AS nombre,COUNT(*) AS valor FROM unidad_pedido u JOIN detalle_pedido d ON d.detalle_id=u.detalle_id JOIN pedido p ON p.pedido_id=d.pedido_id'+where+' GROUP BY u.estado_validacion',bind)
        rutas=self.bd.varios('SELECT r.estado AS nombre,COUNT(*) AS valor FROM ruta r'+filtro('r.fecha_ruta')+' GROUP BY r.estado',bind)
        cnt_alertas=self.bd.uno('SELECT COUNT(*) AS n FROM notificacion n'+filtro('n.fecha_hora'),bind)['n']
        cnt_inc=self.bd.uno('SELECT COUNT(*) AS n FROM incidencia_packing i JOIN validacion_packing v ON v.validacion_id=i.validacion_id'+filtro('v.fecha_hora'),bind)['n']
        distritos=self.bd.varios('''SELECT d.distrito AS nombre,COUNT(*) AS valor FROM pedido p
          JOIN direccion_entrega d ON d.direccion_id=p.direccion_id'''+where+' GROUP BY d.distrito ORDER BY valor DESC LIMIT 7',bind)
        por_dia=self.bd.varios('''SELECT SUBSTR(p.fecha_pedido,1,7) AS nombre,COUNT(*) AS valor
          FROM pedido p'''+where+' GROUP BY SUBSTR(p.fecha_pedido,1,7) ORDER BY nombre',bind)
        # Indicador sólo histórico de entregas registradas; evita comparar cambios de estado en simultáneo.
        ent_total=sum(int(i['valor']) for i in entrega)
        exitos=sum(int(i['valor']) for i in entrega if i['nombre']=='EXITOSA')
        return {'modo':self.modo,'filtro_mes':mes,
         'kpis':{'pedidos':k_total,'entregados':k_entregados,'incidencias':cnt_inc,
             'rutas':sum(int(i['valor']) for i in rutas),'notificaciones':cnt_alertas,
             'efectividad':round(exitos/ent_total*100,1) if ent_total else 0,
             'entregas_registradas':ent_total},
         'graficos':{'estados':estado,'packing':unidades,'rutas':rutas,'entregas':entrega,
                    'distritos':distritos,'mensual':por_dia},
         'actualizado':datetime.now(ZoneInfo('America/Lima')).isoformat(timespec='seconds')}

    def operar(self,nombre,datos):
        if not isinstance(datos,dict):raise EntradaInvalida('Datos de operación inválidos.')
        def entero(k):
            try:return int(datos[k])
            except (KeyError,TypeError,ValueError):raise EntradaInvalida(f'{k}: número entero obligatorio.')
        def real(k):
            try:return float(datos[k])
            except (KeyError,TypeError,ValueError):raise EntradaInvalida(f'{k}: número obligatorio.')
        if nombre=='packing_validar':
            return self.packing.validar_escaneo(entero('unidad_id'),entero('operario_id'),str(datos.get('sku','')),str(datos.get('serie','')))
        if nombre=='packing_resolver':
            if datos.get('confirmacion') is not True:raise EntradaInvalida('Debe confirmar verificación visual.')
            return self.packing.resolver_incidencia(entero('incidencia_id'),entero('supervisor_id'),True)
        if nombre=='packing_cerrar':return self.packing.completar_packing(entero('pedido_id'),entero('operario_id'))
        if nombre=='ruta_asignar':
            pedidos=[int(i.strip()) for i in str(datos.get('pedidos','')).split(',') if i.strip().isdigit()]
            return self.ruteo.asignar_ruta(entero('vehiculo_id'),entero('conductor_id'),entero('operador_id'),pedidos,real('distancia_km'),entero('duracion_min'))
        if nombre=='ruta_iniciar':return self.ruteo.iniciar_recorrido(entero('ruta_id'),entero('conductor_id'))
        if nombre=='entrega_gps':return self.entrega.registrar_gps(entero('ruta_id'),real('latitud'),real('longitud'),real('velocidad_kmh'))
        if nombre=='entrega_eta':return self.entrega.actualizar_eta(entero('pedido_id'),entero('gps_id'),entero('minutos'))
        if nombre=='entrega_proximidad':return self.entrega.detectar_proximidad(entero('pedido_id'),entero('gps_id'),entero('radio_m'))
        if nombre=='entrega_domicilio':return self.entrega.marcar_domicilio(entero('pedido_id'),entero('conductor_id'))
        if nombre=='entrega_confirmar':return self.entrega.registrar_entrega(entero('pedido_id'),entero('conductor_id'),str(datos.get('resultado','EXITOSA')),str(datos.get('motivo','')))
        raise EntradaInvalida('Operación desconocida.')

class Handler(BaseHTTPRequestHandler):
    app:Aplicacion
    def _json(self,status,payload):
        raw=json.dumps(payload,ensure_ascii=False,default=str).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)
    def _csv(self,nombre,contenido):
        # Excel abre UTF-8 correctamente con BOM; los CSV se ofrecen solo en localhost.
        raw=('\ufeff'+contenido).encode('utf-8')
        safe=re.sub(r'[^a-z0-9_-]','_',nombre.lower())[:45]
        self.send_response(200)
        self.send_header('Content-Type','text/csv; charset=utf-8')
        self.send_header('Content-Disposition',f'attachment; filename="ripley_{safe}.csv"')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)

    def _request(self):
        uri=urlparse(self.path); path=uri.path; pars={k:v[0] for k,v in parse_qs(uri.query).items()}
        if self.command=='GET' and path=='/':
            data=(ROOT/'web/index.html').read_bytes();mime='text/html; charset=utf-8'
            self.send_response(200);self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data);return
        if self.command=='GET' and path in ('/web/style.css','/web/app.js'):
            data=(ROOT/path.lstrip('/')).read_bytes()
            self.send_response(200);self.send_header('Content-Type','text/css; charset=utf-8' if path.endswith('css') else 'application/javascript; charset=utf-8')
            self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data);return
        if not path.startswith('/api/'):raise EntradaInvalida('Ruta no encontrada.')
        parts=path.strip('/').split('/')
        body={}
        if self.command in ('POST','PUT','DELETE'):
            n=int(self.headers.get('Content-Length','0'))
            if n>500_000:raise EntradaInvalida('Solicitud demasiado grande (máximo 500 KB).')
            if n:body=json.loads(self.rfile.read(n).decode('utf-8'))
        if parts==['api','salud'] and self.command=='GET':
            return self._json(200,{'ok':self.app.bd.probar_conexion(),'modo':self.app.modo})
        if parts==['api','dashboard'] and self.command=='GET':return self._json(200,self.app.dashboard(pars))
        if parts==['api','ocr'] and self.command=='POST':
            from ocr_etiquetas import decidir
            return self._json(201,decidir(self.app,body))
        if parts==['api','analitica','resumen'] and self.command=='GET':
            return self._json(200,{'evaluacion':self.app.analitica.latest(),'guardados':self.app.analitica.saved(),'evidencia':self.app.analitica.evidence(),'opciones':self.app.analitica.options(),'historicos':self.app.bd.uno("SELECT COUNT(*) AS n FROM pedido WHERE codigo_pedido LIKE 'L10-DUMMY-%'")['n']})
        if parts==['api','analitica','cargar'] and self.command=='POST':
            if body.get('confirmar') is not True:raise EntradaInvalida('Confirme la carga de datos dummy.')
            return self._json(201,seed_history(self.app.bd.engine))
        if parts==['api','analitica','entrenar'] and self.command=='POST':
            return self._json(201,self.app.analitica.train())
        if parts==['api','analitica','validar'] and self.command=='POST':
            from validar import evaluar, escenarios
            return self._json(200,{'validacion':evaluar(self.app.analitica),'escenarios':escenarios(self.app.analitica)})
        if parts==['api','analitica','planificar'] and self.command=='POST':
            return self._json(201,plan(self.app.analitica,body))
        if parts==['api','analitica','decidir'] and self.command=='POST':
            return self._json(201,self.app.analitica.decide(body.get('herramienta'),int(body.get('id')),body))

        if parts==['api','insumos','catalogo'] and self.command=='GET':
            return self._json(200,self.app.insumos.catalogo())
        if parts==['api','insumos','resumen'] and self.command=='GET':
            return self._json(200,self.app.insumos.resumen(pars))
        if parts==['api','insumos','registros'] and self.command=='GET':
            return self._json(200,self.app.insumos.registros(pars.get('tipo',''),pars,limit=20))
        if parts==['api','insumos','exportar'] and self.command=='GET':
            tipo=pars.get('tipo','')
            csv_text=self.app.insumos.csv(tipo,pars)
            return self._csv(tipo,csv_text)
        if parts==['api','insumos','plantilla'] and self.command=='GET':
            tipo=pars.get('tipo','')
            csv_text=self.app.insumos.plantilla(tipo)
            return self._csv('plantilla_'+tipo,csv_text)
        if parts==['api','insumos','capturar'] and self.command=='POST':
            res=self.app.insumos.insertar(body.get('tipo',''),[body.get('fila',{})],
                        body.get('fuente',''),body.get('simulado'))
            return self._json(201,res)
        if parts==['api','insumos','importar'] and self.command=='POST':
            res=self.app.insumos.importar_csv(body.get('tipo',''),body.get('csv',''),
                         body.get('fuente',''),body.get('simulado'))
            return self._json(201,res)

        if len(parts)==3 and parts[:2]==['api','catalogos']:
            if self.command=='GET':return self._json(200,self.app.list_catalogo(parts[2],pars))
            if self.command=='POST':return self._json(201,self.app.gestionar(parts[2],'POST',None,body))
        if len(parts)==4 and parts[:2]==['api','catalogos'] and self.command in ('PUT','DELETE'):
            return self._json(200,self.app.gestionar(parts[2],self.command,parts[3],body))
        if len(parts)==3 and parts[:2]==['api','consultas'] and self.command=='GET':
            return self._json(200,self.app.consultar(parts[2],pars))
        if len(parts)==4 and parts[:2]==['api','detalle'] and self.command=='GET':
            return self._json(200,self.app.detalle(parts[2],int(parts[3])))
        if len(parts)==3 and parts[:2]==['api','operaciones'] and self.command=='POST':
            return self._json(200,self.app.operar(parts[2],body))
        raise EntradaInvalida('Ruta u operación no disponible.')
    def _dispatch(self):
        try:self._request()
        except (EntradaInvalida,InsumoInvalido,ReglaNegocioError,ValueError,KeyError) as e:
            self._json(400,{'error':str(e)})
        except IntegrityError as e:
            self._json(409,{'error':'No se pudo guardar o eliminar: el registro ya existe o tiene relaciones con otros datos.'})
        except SQLAlchemyError as e:
            self._json(500,{'error':'Error de consulta en la base de datos. Revise la conexión y el esquema.'})
        except Exception as e:
            self._json(500,{'error':'No se pudo completar la operación: '+str(e)[:250]})
    do_GET=do_POST=do_PUT=do_DELETE=_dispatch
    def log_message(self,*a):pass

def crear_servidor(url:str='sqlite:///'+str(ROOT/'ripley_demo.db'),port:int=8765):
    app=Aplicacion(url)
    handler=type('RipleyRequestHandler',(Handler,),{'app':app})
    srv=ThreadingHTTPServer(('127.0.0.1',int(port)),handler)
    return srv

if __name__=='__main__':
    import argparse,webbrowser
    a=argparse.ArgumentParser();a.add_argument('--port',type=int,default=8765)
    a.add_argument('--url',default=os.getenv('RIPLEY_DB_URL','sqlite:///'+str(ROOT/'ripley_demo.db')))
    a.add_argument('--abrir',action='store_true');args=a.parse_args()
    server=crear_servidor(args.url,args.port)
    print(f'RIPLEY LAB10 | {server.RequestHandlerClass.app.modo} | http://127.0.0.1:{args.port}')
    if args.abrir:
        threading.Timer(.35,lambda:webbrowser.open(f'http://127.0.0.1:{args.port}')).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
