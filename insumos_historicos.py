"""Captura verificable de insumos logísticos para el futuro Lab de optimización/ML.

NO entrena modelos ni fabrica series históricas. Lee las 20 tablas operativas y
permite incorporar observaciones de campañas y métricas reales faltantes mediante
captura manual o CSV. Separa explícitamente datos simulados de reales no verificados.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, datetime
from hashlib import sha256
from io import StringIO
import json
import math
import re

from sqlalchemy import (
    Table, MetaData, Column, Integer, String, Text, UniqueConstraint,
    select, text
)

# Campos adicionales de medición que NO existen en las 20 tablas operativas.
# Todos conservan unidades explícitas para reutilizarse en otro laboratorio.
CAPTURAS = {
    'packing_hist': {
        'titulo': 'Packing · tiempos y errores observados',
        'campos': {
            'pedido_id': ('entero', 'ID pedido'),
            'sku': ('texto', 'SKU'),
            'duracion_min': ('decimal', 'Duración real de packing (min)'),
            'intentos_escaneo': ('entero', 'Intentos de escaneo'),
            'errores_escaneo': ('entero', 'Errores detectados'),
            'unidades': ('entero', 'Unidades procesadas'),
            'turno': ('texto', 'Turno'),
            'campana': ('texto', 'Campaña / temporada'),
        },
        'mediciones_clave': ['duracion_min','intentos_escaneo','errores_escaneo'],
    },
    'ruteo_hist': {
        'titulo': 'Ruteo · distancia, duración y costos reales',
        'campos': {
            'ruta_id': ('entero', 'ID ruta'),
            'distancia_real_km': ('decimal', 'Distancia real (km)'),
            'duracion_real_min': ('decimal', 'Duración real (min)'),
            'combustible_l': ('decimal', 'Combustible consumido (L)'),
            'costo_soles': ('decimal', 'Costo total (S/)'),
            'congestion': ('texto', 'Condición de tráfico'),
            'pedidos_atendidos': ('entero', 'Pedidos atendidos'),
            'campana': ('texto', 'Campaña / temporada'),
        },
        'mediciones_clave': ['distancia_real_km','duracion_real_min','combustible_l','costo_soles'],
    },
    'entrega_hist': {
        'titulo': 'Entrega · demoras y cliente presente',
        'campos': {
            'pedido_id': ('entero', 'ID pedido'),
            'hora_real_llegada': ('fecha_hora', 'Hora real de llegada'),
            'demora_min': ('decimal', 'Demora real vs. cita (min)'),
            'cliente_presente': ('booleano', 'Cliente presente (1/0)'),
            'resultado': ('texto', 'Resultado de entrega'),
            'preaviso_min': ('decimal', 'Anticipación de aviso (min)'),
            'tiempo_servicio_min': ('decimal', 'Tiempo de servicio (min)'),
            'campana': ('texto', 'Campaña / temporada'),
        },
        'mediciones_clave': ['hora_real_llegada','resultado','tiempo_servicio_min'],
    },
    'demanda_hist': {
        'titulo': 'Demanda · registros diarios por zona',
        'campos': {
            'distrito': ('texto', 'Distrito / zona'),
            'canal': ('texto', 'Canal de venta'),
            'pedidos': ('entero', 'Pedidos recibidos'),
            'unidades': ('entero', 'Unidades vendidas'),
            'volumen_m3': ('decimal', 'Volumen (m³)'),
            'peso_kg': ('decimal', 'Peso total (kg)'),
            'campana': ('texto', 'Campaña / temporada'),
        },
        'mediciones_clave': ['distrito','pedidos','unidades'],
    },
}

# Los SELECT no contienen identificadores ni expresiones procedentes del navegador.
FUENTES = {
 'pedidos': {'titulo':'Pedidos y líneas de producto', 'fecha':'fecha_evento',
  'columnas_clave':['pedido_id','sku','cantidad','distrito','peso_kg','volumen_m3'],
  'sql':'''SELECT p.fecha_pedido AS fecha_evento,p.pedido_id,p.codigo_pedido,
             p.canal,p.estado,p.fecha_prometida,d.distrito,
             dp.sku,dp.cantidad,pr.categoria,pr.peso_kg,pr.volumen_m3
          FROM pedido p JOIN direccion_entrega d ON d.direccion_id=p.direccion_id
          JOIN detalle_pedido dp ON dp.pedido_id=p.pedido_id
          JOIN producto pr ON pr.sku=dp.sku ORDER BY p.fecha_pedido,p.pedido_id'''
 },
 'packing': {'titulo':'Historial de validaciones de packing','fecha':'fecha_evento',
  'columnas_clave':['pedido_id','unidad_id','resultado','metodo','operario_id'],
  'sql':'''SELECT v.fecha_hora AS fecha_evento,p.pedido_id,v.unidad_id,
              v.operario_id,v.metodo,v.sku_leido,v.resultado,
              u.estado_validacion,d.sku AS sku_esperado,
              i.tipo AS tipo_incidencia,i.estado AS estado_incidencia
         FROM validacion_packing v JOIN unidad_pedido u ON u.unidad_id=v.unidad_id
         JOIN detalle_pedido d ON d.detalle_id=u.detalle_id
         JOIN pedido p ON p.pedido_id=d.pedido_id
         LEFT JOIN incidencia_packing i ON i.validacion_id=v.validacion_id
         ORDER BY v.fecha_hora,v.validacion_id'''
 },
 'ruteo': {'titulo':'Planes y asignaciones de ruta','fecha':'fecha_evento',
  'columnas_clave':['ruta_id','vehiculo_id','distancia_planificada_km','duracion_planificada_min',
                    'distancia_real_km','duracion_real_min'],
  'sql':'''SELECT r.fecha_ruta AS fecha_evento,r.ruta_id,r.codigo_ruta,r.vehiculo_id,
             r.conductor_id,r.estado, r.distancia_estimada_km AS distancia_planificada_km,
             r.duracion_estimada_min AS duracion_planificada_min,
             v.capacidad_kg,v.capacidad_m3,
             (SELECT COUNT(*) FROM parada_ruta par WHERE par.ruta_id=r.ruta_id) AS paradas,
             (SELECT SUM(d.cantidad*pr.peso_kg)
              FROM parada_ruta par JOIN detalle_pedido d ON d.pedido_id=par.pedido_id
              JOIN producto pr ON pr.sku=d.sku WHERE par.ruta_id=r.ruta_id) AS peso_cargado_kg,
             (SELECT SUM(d.cantidad*pr.volumen_m3)
              FROM parada_ruta par JOIN detalle_pedido d ON d.pedido_id=par.pedido_id
              JOIN producto pr ON pr.sku=d.sku WHERE par.ruta_id=r.ruta_id) AS volumen_cargado_m3,
             NULL AS distancia_real_km,NULL AS duracion_real_min,NULL AS combustible_l
         FROM ruta r JOIN vehiculo v ON v.vehiculo_id=r.vehiculo_id
         ORDER BY r.fecha_ruta,r.ruta_id'''
 },
 'gps': {'titulo':'Posiciones GPS observadas','fecha':'fecha_evento',
  'columnas_clave':['ruta_id','vehiculo_id','latitud','longitud','velocidad_kmh'],
  'sql':'''SELECT g.fecha_hora AS fecha_evento,g.gps_id,g.ruta_id,g.vehiculo_id,
           g.latitud,g.longitud,g.velocidad_kmh,g.senal
           FROM posicion_gps g ORDER BY g.fecha_hora,g.gps_id'''
 },
 'eta': {'titulo':'Pronósticos ETA y resultado final','fecha':'fecha_evento',
  'columnas_clave':['pedido_id','hora_estimada','trafico','hora_real'],
  'sql':'''SELECT e.fecha_calculo AS fecha_evento,e.eta_id,e.pedido_id,e.gps_id,
           e.hora_estimada,e.tipo,e.trafico,
           (SELECT MIN(en.hora_real) FROM entrega en
            WHERE en.pedido_id=e.pedido_id AND en.resultado='EXITOSA') AS hora_real
           FROM pronostico_eta e ORDER BY e.fecha_calculo,e.eta_id'''
 },
 'entregas': {'titulo':'Intentos y resultados de entrega','fecha':'fecha_evento',
  'columnas_clave':['pedido_id','resultado','intento','hora_real'],
  'sql':'''SELECT e.hora_real AS fecha_evento,e.entrega_id,e.pedido_id,e.parada_id,
                e.conductor_id,e.intento,e.resultado,e.motivo_falla,e.hora_real,
                p.fecha_prometida
           FROM entrega e JOIN pedido p ON p.pedido_id=e.pedido_id
           ORDER BY e.hora_real,e.entrega_id'''
 },
 'demanda': {'titulo':'Demanda diaria por distrito y canal','fecha':'fecha_evento',
  'columnas_clave':['distrito','canal','pedidos','unidades'],
  'sql':'''SELECT p.fecha_pedido AS fecha_evento,d.distrito,p.canal,
            COUNT(DISTINCT p.pedido_id) AS pedidos,SUM(dp.cantidad) AS unidades,
            SUM(dp.cantidad*pr.peso_kg) AS peso_kg,
            SUM(dp.cantidad*pr.volumen_m3) AS volumen_m3
           FROM pedido p JOIN direccion_entrega d ON d.direccion_id=p.direccion_id
           JOIN detalle_pedido dp ON dp.pedido_id=p.pedido_id
           JOIN producto pr ON pr.sku=dp.sku
           GROUP BY p.fecha_pedido,d.distrito,p.canal
           ORDER BY p.fecha_pedido,d.distrito,p.canal'''
 },
 'avisos': {'titulo':'Notificaciones enviadas','fecha':'fecha_evento',
  'columnas_clave':['pedido_id','tipo','estado_envio','fecha_evento'],
  'sql':'''SELECT n.fecha_hora AS fecha_evento,n.notificacion_id,n.pedido_id,
              n.tipo,n.canal,n.estado_envio
           FROM notificacion n ORDER BY n.fecha_hora,n.notificacion_id'''
 },
}

metadatos_bd = MetaData()
T_INS = Table('insumo_historico', metadatos_bd,
    Column('insumo_id', Integer, primary_key=True, autoincrement=True),
    Column('tipo', String(30), nullable=False),
    Column('fecha_evento', String(19), nullable=False),
    Column('anio', Integer, nullable=False),
    Column('trimestre', Integer, nullable=False),
    Column('referencia', String(80)),
    Column('fuente', String(140), nullable=False),
    Column('simulado', Integer, nullable=False),
    Column('datos_json', Text, nullable=False),
    Column('capturado_en', String(19), nullable=False),
    Column('huella', String(64), nullable=False, unique=True),
)

class InsumoInvalido(ValueError):
    pass


def _fecha(raw):
    if raw is None: raise InsumoInvalido('fecha_evento obligatoria (AAAA-MM-DD).')
    raw=str(raw).strip().replace('T',' ')
    try:
        if len(raw)==10: dt=datetime.combine(date.fromisoformat(raw),datetime.min.time())
        else: dt=datetime.fromisoformat(raw)
        if dt.tzinfo is not None: raise ValueError()
        if not (2000 <= dt.year <= 2100): raise ValueError()
        return raw[:19],dt.year,(dt.month-1)//3+1
    except (TypeError,ValueError):
        raise InsumoInvalido('Fecha inválida; use AAAA-MM-DD o AAAA-MM-DD HH:MM:SS sin zona horaria.')


def _numero(raw,kind,name):
    if raw in ('',None):return None
    try:
        if kind=='entero':
            if str(raw).strip().startswith(('+','-')): # enteros negativos no permitidos
                if str(raw).strip().startswith('-'):raise ValueError()
            v=float(raw)
            if not v.is_integer() or v<0 or v>100_000_000:raise ValueError()
            return int(v)
        if kind=='decimal':
            v=float(raw)
            if not math.isfinite(v) or v<0 or v>1_000_000_000:raise ValueError()
            return round(v,4)
        if kind=='booleano':
            if raw in ('1',1,True,'sí','si','SI','Sí'):return 1
            if raw in ('0',0,False,'no','NO','No'):return 0
            raise ValueError()
    except (TypeError,ValueError):pass
    raise InsumoInvalido(f'{name}: valor {kind} inválido.')


def _limpiar_fila(tipo,row,fuente,simulado):
    if tipo not in CAPTURAS:raise InsumoInvalido('Tipo de insumo no permitido.')
    if not isinstance(row,dict):raise InsumoInvalido('Cada fila debe ser un objeto con columnas.')
    # Un único campo de tiempo para todos los datos históricos, comparable por año/trimestre.
    fecha,anio,tri=_fecha(row.get('fecha_evento'))
    permitidos=set(CAPTURAS[tipo]['campos'])|{'fecha_evento','referencia'}
    extras=set(row)-permitidos
    if extras:raise InsumoInvalido('Columnas no reconocidas o fila CSV con demasiados valores: '+', '.join(sorted(map(str,extras))))
    data={}
    for k,(kind,label) in CAPTURAS[tipo]['campos'].items():
        valor=row.get(k)
        if valor in ('',None):data[k]=None;continue
        if kind in ('decimal','entero','booleano'):
            data[k]=_numero(valor,kind,k)
        elif kind=='fecha_hora':
            data[k]=_fecha(valor)[0]
        else:
            v=str(valor).strip()
            if len(v)>160:raise InsumoInvalido(f'{k}: supera 160 caracteres.')
            data[k]=v or None
    if not any(v is not None for v in data.values()):
        raise InsumoInvalido('Debe completar al menos una medición además de la fecha.')
    referencia=str(row.get('referencia') or '').strip()[:80] or None
    guardado={'tipo':tipo,'fecha_evento':fecha,'anio':anio,'trimestre':tri,
             'referencia':referencia,'fuente':fuente,'simulado':int(simulado),
             'datos_json':json.dumps(data,ensure_ascii=False,sort_keys=True),
             'capturado_en':datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
    # Huella estable; doble importación del mismo CSV no duplica observaciones.
    e=json.dumps({k:v for k,v in guardado.items() if k!='capturado_en'},sort_keys=True,ensure_ascii=False)
    guardado['huella']=sha256(e.encode('utf-8')).hexdigest()
    return guardado


class AlmacenInsumos:
    def __init__(self,engine,es_demo=False):
        self.engine=engine
        self.es_demo=es_demo
        metadatos_bd.create_all(engine, tables=[T_INS])

    @staticmethod
    def catalogo():
        return {'capturas':CAPTURAS, 'fuentes':{k:{'titulo':v['titulo'],
          'columnas_clave':v['columnas_clave']} for k,v in FUENTES.items()},
          'aviso':'La base de demostración incluye históricos dummy 2023–noviembre 2026. No son datos reales de Ripley.'}

    @staticmethod
    def _filtros(filtros):
        anio=str(filtros.get('anio','')).strip()
        tri=str(filtros.get('trimestre','')).strip()
        if anio and (not re.fullmatch(r'20\d{2}',anio) or int(anio)>2100):
            raise InsumoInvalido('Año inválido.')
        if tri and tri not in ('1','2','3','4'):raise InsumoInvalido('Trimestre inválido.')
        return int(anio) if anio else None,int(tri) if tri else None

    def _source_rows(self,nombre):
        if nombre not in FUENTES:raise InsumoInvalido('Dataset desconocido.')
        with self.engine.connect() as cn:
            # Los inputs históricos requieren volumen acotado para mantener interfaz ágil.
            rows=cn.execute(text(FUENTES[nombre]['sql']+' LIMIT 20001')).mappings().all()
        if len(rows)>20000:
            raise InsumoInvalido('Hay más de 20 000 filas en el dataset; subdivida el histórico antes de exportar.')
        return [dict(r) for r in rows]

    def _stage_rows(self,tipo):
        if tipo not in CAPTURAS:raise InsumoInvalido('Tipo histórico desconocido.')
        with self.engine.connect() as cn:
            rows=cn.execute(select(T_INS).where(T_INS.c.tipo==tipo)
                            .order_by(T_INS.c.fecha_evento,T_INS.c.insumo_id).limit(20001)).mappings().all()
        if len(rows)>20000:
            raise InsumoInvalido('Hay más de 20 000 filas; filtre el período desde la base antes de exportar.')
        out=[]
        for r in rows:
            d=dict(r); payload=json.loads(d.pop('datos_json'))
            # Incluimos metadatos y mediciones en columnas, no JSON anidado.
            out.append({k:v for k,v in d.items() if k!='huella'}|payload)
        return out

    def registros(self,nombre,filtros,limit=100):
        anio,tri=self._filtros(filtros)
        if nombre in FUENTES:
            rows=self._source_rows(nombre)
            origen='SIMULADO' if self.es_demo else 'NO_VERIFICADO'
            rows=[{'procedencia':('SIMULADO' if self.es_demo or str(r.get('codigo_pedido','')).startswith('L10-DUMMY-') or str(r.get('codigo_ruta','')).startswith('L10-DUMMY-') else origen),'fuente':'BD operativa del prototipo (cohorte Lab10 dummy; otros datos no verificados en MySQL)',**r} for r in rows]
        elif nombre in CAPTURAS:
            rows=self._stage_rows(nombre)
            rows=[{'procedencia':('SIMULADO' if r['simulado'] else 'DECLARADO_REAL'),**r} for r in rows]
        else:raise InsumoInvalido('Dataset no permitido.')
        res=[]
        for r in rows:
            fecha=r.get('fecha_evento')
            if not fecha:continue
            try: _,aa,tt=_fecha(fecha)
            except InsumoInvalido:continue
            if (anio is None or aa==anio) and (tri is None or tt==tri):
                res.append({'anio':aa,'trimestre':tt,**r})
        return {'tipo':nombre,'total':len(res),'rows':res[:limit] if limit else res,
                'registros_no_mostrados':max(len(res)-limit,0) if limit else 0}

    def resumen(self,filtros):
        self._filtros(filtros)
        resultados=[];per=defaultdict(lambda:defaultdict(int)); total=0
        fecha_anios=set(); reales=0; simulados=0
        for nombre,meta in ({**FUENTES,**CAPTURAS}).items():
            info=self.registros(nombre,filtros,limit=None)
            rows=info['rows']; n=len(rows); total+=n
            campos=(meta.get('columnas_clave') or meta.get('mediciones_clave') or [])
            if not campos:campos=['fecha_evento']
            presentes=sum(1 for r in rows for k in campos if r.get(k) is not None and r.get(k)!='')
            cobertura=round(100*presentes/(len(campos)*n),1) if n else None
            by_quarter=defaultdict(int)
            for r in rows:
                key=f"{r['anio']}-T{r['trimestre']}"
                by_quarter[key]+=1
                fecha_anios.add(r['anio'])
                per[key][nombre]+=1
                if r.get('procedencia')=='SIMULADO':simulados+=1
                if r.get('procedencia')=='DECLARADO_REAL':reales+=1
            resultados.append({'tipo':nombre,'titulo':meta['titulo'],
                 'total':n,'campos_clave':campos,'cobertura_pct':cobertura,
                 'periodos':len(by_quarter),'series':dict(sorted(by_quarter.items())),
                 'captura':nombre in CAPTURAS})
        # Ventana explícita 2023–2026 para evidenciar trimestres aún no recopilados.
        # No se inventan registros ni se imputan valores: los faltantes son cero.
        filtrado_anio,filtrado_tri=self._filtros(filtros)
        anios_ventana=sorted(set(range(2023,2027)) | fecha_anios)
        series=[]
        for y in anios_ventana:
            if filtrado_anio and y!=filtrado_anio: continue
            for q in range(1,5):
                if filtrado_tri and q!=filtrado_tri: continue
                periodo=f'{y}-T{q}';items=per.get(periodo,{})
                series.append({'periodo':periodo,'total':sum(items.values()),
                               'faltante':not bool(items),**dict(items)})
        faltantes=sum(1 for x in series if x['faltante'])
        return {'datasets':resultados,'registros':total,'anios':sorted(fecha_anios),
                'anios_ventana':anios_ventana,'trimestres_observados':len(per),
                'trimestres_esperados':len(series),'trimestres_sin_datos':faltantes,
                'declarados_reales':reales,'simulados':simulados,
                'historico_por_periodo':series,
                'leyenda':('Los registros base están simulados en modo demo; los importados '
                           'se etiquetan según la declaración de quien los carga. '
                           'Los períodos con 0 registros NO tienen información histórica. '
                           'La cobertura mide disponibilidad de campos, NO precisión del modelo.')}

    def insertar(self,tipo,filas,fuente,simulado):
        if tipo not in CAPTURAS:raise InsumoInvalido('Categoría no permitida.')
        if not isinstance(fuente,str) or len(fuente.strip())<3 or len(fuente.strip())>140:
            raise InsumoInvalido('Identifique la fuente (3 a 140 caracteres).')
        if simulado not in (True,False):raise InsumoInvalido('Debe declarar si los datos son simulados.')
        if not isinstance(filas,list) or not 1<=len(filas)<=1500:
            raise InsumoInvalido('Envíe de 1 a 1500 observaciones por lote.')
        todos=[]
        for i,row in enumerate(filas,1):
            try:todos.append(_limpiar_fila(tipo,row,fuente.strip(),simulado))
            except InsumoInvalido as e:raise InsumoInvalido(f'Fila {i}: {e}')
        nuevos=0;repetidos=0
        with self.engine.begin() as cn:
            for record in todos:
                existe=cn.execute(select(T_INS.c.insumo_id).where(T_INS.c.huella==record['huella'])).first()
                if existe:repetidos+=1;continue
                cn.execute(T_INS.insert().values(**record));nuevos+=1
        return {'insertados':nuevos,'duplicados_omitidos':repetidos,
                'tipo':tipo,'fuente':fuente.strip(),'simulados':simulado}

    def importar_csv(self,tipo,csv_text,fuente,simulado):
        if not isinstance(csv_text,str) or len(csv_text.encode('utf-8'))>450_000:
            raise InsumoInvalido('CSV inválido o superior a 450 KB.')
        parser=csv.DictReader(StringIO(csv_text.lstrip('\ufeff')))
        if not parser.fieldnames or 'fecha_evento' not in parser.fieldnames:
            raise InsumoInvalido('El CSV debe contener la columna fecha_evento.')
        if len(set(parser.fieldnames)) != len(parser.fieldnames):
            raise InsumoInvalido('El CSV tiene encabezados repetidos.')
        filas=list(parser)
        return self.insertar(tipo,filas,fuente,simulado)

    @staticmethod
    def _texto_csv(rows,headers):
        s=StringIO();wr=csv.DictWriter(s,fieldnames=headers,extrasaction='ignore',lineterminator='\n')
        wr.writeheader()
        for row in rows:
            # Defensa frente a inyección de fórmulas si el CSV se abre en Excel.
            safe={}
            for k in headers:
                val=row.get(k)
                if isinstance(val,str) and val[:1] in ('=','+','@','\t','\r'):
                    val="'"+val
                safe[k]='' if val is None else val
            wr.writerow(safe)
        return s.getvalue()

    def csv(self,tipo,filtros):
        res=self.registros(tipo,filtros,limit=None)
        if tipo in FUENTES:
            fields=['procedencia','fuente','anio','trimestre','fecha_evento']
        else:
            fields=['procedencia','fuente','simulado','anio','trimestre','fecha_evento',
                    'referencia','capturado_en']+list(CAPTURAS[tipo]['campos'])
        otros=sorted({k for row in res['rows'] for k in row if k not in fields and k!='insumo_id'})
        return self._texto_csv(res['rows'],fields+otros)

    def plantilla(self,tipo):
        if tipo not in CAPTURAS:raise InsumoInvalido('Plantilla desconocida.')
        return self._texto_csv([],['fecha_evento','referencia']+list(CAPTURAS[tipo]['campos']))
