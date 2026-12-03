"""Casos de uso del Sistema Logístico Inteligente Ripley (Laboratorio 08).
Toda consulta parametriza valores; las escrituras de cada operación usan transacciones.
Compatible con SQLAlchemy sobre MySQL 8; SQLite únicamente para pruebas locales.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from math import radians, sin, cos, atan2, sqrt
from uuid import uuid4
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from .dominio import UnidadPedido, Vehiculo, Pedido, EventoProximidad, Entrega


class ReglaNegocioError(ValueError):
    """Precondición funcional incumplida; se muestra al operador."""


def _ahora() -> datetime:
    return datetime.now(ZoneInfo('America/Lima')).replace(tzinfo=None, microsecond=0)


class BaseDatos:
    def __init__(self, url: str):
        self.engine: Engine = create_engine(url, future=True, pool_pre_ping=True)

    def uno(self, sql: str, args: dict | None = None, cn=None) -> dict | None:
        if cn is None:
            with self.engine.connect() as c:
                r = c.execute(text(sql), args or {}).mappings().first()
        else:
            r = cn.execute(text(sql), args or {}).mappings().first()
        return dict(r) if r is not None else None

    def varios(self, sql: str, args: dict | None = None, cn=None) -> list[dict]:
        if cn is None:
            with self.engine.connect() as c:
                rows = c.execute(text(sql), args or {}).mappings().all()
        else:
            rows = cn.execute(text(sql), args or {}).mappings().all()
        return [dict(r) for r in rows]

    def ejecutar(self, sql: str, args: dict | None = None, cn=None):
        if cn is None:
            with self.engine.begin() as c:
                return c.execute(text(sql), args or {}).rowcount
        return cn.execute(text(sql), args or {})

    def probar_conexion(self) -> bool:
        return int(self.uno('SELECT 1 AS ok')['ok']) == 1

    def cerrar(self):
        self.engine.dispose()


class RepositorioRipley:
    """Adaptador SQL único: mantiene fuera de la interfaz las consultas de persistencia."""
    def __init__(self, db: BaseDatos):
        self.db = db

    def pedido(self, pedido_id: int, cn=None):
        return self.db.uno('SELECT * FROM pedido WHERE pedido_id=:id', {'id': pedido_id}, cn)

    def empleado(self, empleado_id: int, cn=None):
        return self.db.uno('SELECT * FROM empleado WHERE empleado_id=:id', {'id': empleado_id}, cn)

    def vehiculo(self, vehiculo_id: int, cn=None):
        return self.db.uno('SELECT * FROM vehiculo WHERE vehiculo_id=:id', {'id': vehiculo_id}, cn)

    def ruta(self, ruta_id: int, cn=None):
        return self.db.uno('SELECT * FROM ruta WHERE ruta_id=:id', {'id': ruta_id}, cn)

    def historial(self, pedido_id: int, anterior: str | None, nuevo: str, origen: str, empleado_id: int | None, cn):
        self.db.ejecutar('''INSERT INTO historial_estado
            (pedido_id,empleado_id,estado_anterior,estado_nuevo,fecha_hora,origen)
            VALUES (:p,:e,:a,:n,:f,:o)''',
            {'p':pedido_id,'e':empleado_id,'a':anterior,'n':nuevo,'f':_ahora(),'o':origen},cn)

    def cambiar_estado(self, pedido_id: int, nuevo: str, origen: str, empleado_id: int | None, cn):
        pedido = self.pedido(pedido_id, cn)
        if pedido is None:
            raise ReglaNegocioError('Pedido inexistente.')
        anterior = pedido['estado']
        if anterior != nuevo:
            self.db.ejecutar('UPDATE pedido SET estado=:n WHERE pedido_id=:p',{'n':nuevo,'p':pedido_id},cn)
            self.historial(pedido_id, anterior, nuevo, origen, empleado_id,cn)

    def validar_empleado(self, empleado_id: int, roles: tuple[str, ...], cn):
        e = self.empleado(empleado_id, cn)
        if not e or e['rol'] not in roles or not e['activo']:
            raise ReglaNegocioError('Empleado inactivo, inexistente o con rol no autorizado.')
        return e


class ServicioPacking:
    def __init__(self, repo: RepositorioRipley):
        self.repo, self.db = repo, repo.db

    def consultar_unidad(self, unidad_id: int) -> dict:
        u=self.db.uno('''SELECT u.unidad_id,u.serie_esperada,u.estado_validacion,
            d.sku,d.pedido_id,p.estado AS estado_pedido
            FROM unidad_pedido u JOIN detalle_pedido d ON u.detalle_id=d.detalle_id
            JOIN pedido p ON p.pedido_id=d.pedido_id WHERE u.unidad_id=:id''',{'id':unidad_id})
        if not u:raise ReglaNegocioError('Unidad inexistente.')
        return u

    def validar_escaneo(self, unidad_id:int, operario_id:int, sku_leido:str,
                       serie_leida:str, metodo:str='ESCANEO') -> dict:
        if metodo not in ('ESCANEO','IMAGEN','MANUAL'):
            raise ReglaNegocioError('Método de validación no permitido.')
        with self.db.engine.begin() as cn:
            self.repo.validar_empleado(operario_id,('OPERARIO_PACKING','SUPERVISOR_PACKING'),cn)
            u=self.db.uno('''SELECT u.unidad_id,u.serie_esperada,u.estado_validacion,
                d.sku,d.pedido_id,p.estado AS estado_pedido FROM unidad_pedido u
                JOIN detalle_pedido d ON u.detalle_id=d.detalle_id
                JOIN pedido p ON p.pedido_id=d.pedido_id WHERE u.unidad_id=:id''', {'id':unidad_id}, cn)
            if not u:raise ReglaNegocioError('Unidad no encontrada.')
            if u['estado_pedido'] not in ('EN_PACKING','PACKING_BLOQUEADO'):
                raise ReglaNegocioError('Pedido no está en packing.')
            if u['estado_validacion']=='VALIDADA':
                raise ReglaNegocioError('Esta unidad ya está validada.')
            no_leido = not sku_leido.strip() or not serie_leida.strip()
            unidad = UnidadPedido(u['unidad_id'], u['sku'], u['serie_esperada'], u['estado_validacion'])
            resultado='NO_LEIDO' if no_leido else ('CORRECTO' if unidad.coincide(sku_leido, serie_leida) else 'INCORRECTO')
            rec=self.db.ejecutar('''INSERT INTO validacion_packing
                (unidad_id,operario_id,fecha_hora,metodo,sku_leido,serie_leida,resultado)
                VALUES (:u,:o,:f,:m,:sku,:serie,:r)''',
                {'u':unidad_id,'o':operario_id,'f':_ahora(),'m':metodo,
                 'sku':sku_leido.strip() or None,'serie':serie_leida.strip() or None,'r':resultado},cn)
            vid=rec.lastrowid
            if resultado=='CORRECTO':
                self.db.ejecutar("UPDATE unidad_pedido SET estado_validacion='VALIDADA' WHERE unidad_id=:u",{'u':unidad_id},cn)
            else:
                tipo = ('CODIGO_ILEGIBLE' if resultado=='NO_LEIDO' else
                        'SKU_INCORRECTO' if sku_leido.strip()!=u['sku'] else 'SERIE_INCORRECTA')
                self.db.ejecutar("UPDATE unidad_pedido SET estado_validacion='BLOQUEADA' WHERE unidad_id=:u",{'u':unidad_id},cn)
                self.db.ejecutar('''INSERT INTO incidencia_packing
                    (validacion_id,tipo,descripcion,estado,supervisor_id,fecha_resolucion)
                    VALUES (:v,:t,:d,'PENDIENTE',NULL,NULL)''',
                    {'v':vid,'t':tipo,'d':'Inconsistencia detectada durante validación '+metodo},cn)
                self.repo.cambiar_estado(u['pedido_id'],'PACKING_BLOQUEADO','PACKING',operario_id,cn)
            return {'validacion_id':vid,'resultado':resultado,'pedido_id':u['pedido_id'],'unidad_id':unidad_id}

    def resolver_incidencia(self, incidencia_id:int, supervisor_id:int, confirmacion_visual:bool) -> dict:
        if not confirmacion_visual:
            raise ReglaNegocioError('Se requiere confirmar la verificación visual del producto.')
        with self.db.engine.begin() as cn:
            self.repo.validar_empleado(supervisor_id,('SUPERVISOR_PACKING',),cn)
            inc=self.db.uno('''SELECT i.*,v.unidad_id,d.pedido_id FROM incidencia_packing i
                JOIN validacion_packing v ON i.validacion_id=v.validacion_id
                JOIN unidad_pedido u ON v.unidad_id=u.unidad_id
                JOIN detalle_pedido d ON u.detalle_id=d.detalle_id
                WHERE i.incidencia_id=:id''', {'id':incidencia_id},cn)
            if not inc or inc['estado']!='PENDIENTE':
                raise ReglaNegocioError('Incidencia inexistente o ya resuelta.')
            self.db.ejecutar('''UPDATE incidencia_packing SET estado='RESUELTA',supervisor_id=:s,
                fecha_resolucion=:f WHERE incidencia_id=:id''',
                {'s':supervisor_id,'f':_ahora(),'id':incidencia_id},cn)
            # El supervisor autoriza la excepción, pero no falsea una coincidencia de SKU/serie.
            # Una unidad bloqueada requerirá un nuevo escaneo correcto antes del cierre.
            return {'incidencia_id':incidencia_id,'estado':'RESUELTA','unidad_id':inc['unidad_id']}

    def completar_packing(self, pedido_id:int, operario_id:int) -> dict:
        with self.db.engine.begin() as cn:
            self.repo.validar_empleado(operario_id,('OPERARIO_PACKING','SUPERVISOR_PACKING'),cn)
            p=self.repo.pedido(pedido_id,cn)
            if not p or p['estado'] not in ('EN_PACKING','PACKING_BLOQUEADO'):
                raise ReglaNegocioError('Pedido no habilitado para finalizar packing.')
            r=self.db.uno('''SELECT COUNT(*) AS total,
                SUM(CASE WHEN u.estado_validacion!='VALIDADA' THEN 1 ELSE 0 END) AS pendientes
                FROM unidad_pedido u JOIN detalle_pedido d ON u.detalle_id=d.detalle_id
                WHERE d.pedido_id=:p''',{'p':pedido_id},cn)
            if not r['total'] or r['pendientes']:
                raise ReglaNegocioError('Todas las unidades deben estar validadas.')
            inc=self.db.uno('''SELECT COUNT(*) AS n FROM incidencia_packing i
               JOIN validacion_packing v ON v.validacion_id=i.validacion_id
               JOIN unidad_pedido u ON u.unidad_id=v.unidad_id
               JOIN detalle_pedido d ON d.detalle_id=u.detalle_id
               WHERE d.pedido_id=:p AND i.estado='PENDIENTE' ''',{'p':pedido_id},cn)['n']
            if inc:raise ReglaNegocioError('Existen incidencias sin resolver.')
            self.repo.cambiar_estado(pedido_id,'VALIDADO','PACKING',operario_id,cn)
            return {'pedido_id':pedido_id,'estado':'VALIDADO'}


class ServicioRuteo:
    def __init__(self, repo:RepositorioRipley):
        self.repo,self.db=repo,repo.db

    def pedidos_disponibles(self) -> list[dict]:
        return self.db.varios('''SELECT p.pedido_id,p.codigo_pedido,p.estado,
            ROUND(SUM(d.cantidad * pr.peso_kg),2) AS peso_kg,
            ROUND(SUM(d.cantidad * pr.volumen_m3),3) AS volumen_m3
            FROM pedido p JOIN detalle_pedido d ON d.pedido_id=p.pedido_id
            JOIN producto pr ON pr.sku=d.sku
            WHERE p.estado='VALIDADO'
            GROUP BY p.pedido_id,p.codigo_pedido,p.estado ORDER BY p.pedido_id''')

    def verificar_capacidad(self, vehiculo_id:int, pedido_ids:list[int]) -> dict:
        ids=list(dict.fromkeys(map(int,pedido_ids)))
        if not ids:raise ReglaNegocioError('Seleccione al menos un pedido.')
        with self.db.engine.connect() as cn:
            v=self.repo.vehiculo(vehiculo_id,cn)
            if not v or not v['disponible']:
                raise ReglaNegocioError('Vehículo no disponible.')
            kg=m3=0.0
            for pid in ids:
                p=self.repo.pedido(pid,cn)
                if not p or not Pedido(p['pedido_id'], p['codigo_pedido'], p['cliente_id'], p['estado']).puede_asignarse():
                    raise ReglaNegocioError(f'Pedido {pid} no está validado o no existe.')
                r=self.db.uno('''SELECT SUM(d.cantidad * pr.peso_kg) AS kg,
                     SUM(d.cantidad * pr.volumen_m3) AS m3
                     FROM detalle_pedido d JOIN producto pr ON pr.sku=d.sku
                     WHERE d.pedido_id=:id''',{'id':pid},cn)
                if r['kg'] is None:raise ReglaNegocioError(f'Pedido {pid} sin productos.')
                kg+=float(r['kg']);m3+=float(r['m3'])
            return {'vehiculo_id':vehiculo_id,'pedidos':ids,'peso_kg':round(kg,2),
                    'volumen_m3':round(m3,3),'capacidad_kg':v['capacidad_kg'],
                    'capacidad_m3':v['capacidad_m3'],
                    'apto':Vehiculo(v['vehiculo_id'], v['placa'], float(v['capacidad_kg']), float(v['capacidad_m3']), bool(v['disponible'])).soporta_carga(kg,m3)}

    def asignar_ruta(self, vehiculo_id:int, conductor_id:int, operador_id:int,
                   pedido_ids:list[int], distancia_km:float, duracion_min:int) -> dict:
        comp=self.verificar_capacidad(vehiculo_id,pedido_ids)
        if not comp['apto']:raise ReglaNegocioError('El peso o volumen excede la capacidad del vehículo.')
        if distancia_km<0 or duracion_min<=0:raise ReglaNegocioError('Distancia/duración inválidas.')
        with self.db.engine.begin() as cn:
            self.repo.validar_empleado(conductor_id,('CONDUCTOR',),cn)
            self.repo.validar_empleado(operador_id,('OPERADOR_LOGISTICO',),cn)
            for pid in comp['pedidos']:
                p=self.repo.pedido(pid,cn)
                if not p or p['estado']!='VALIDADO':
                    raise ReglaNegocioError(f'El pedido {pid} cambió de estado. Vuelva a comprobar.')
            codigo='RT-L08-'+uuid4().hex[:10].upper()
            fecha=_ahora().date()
            r=self.db.ejecutar('''INSERT INTO ruta
                (codigo_ruta,vehiculo_id,conductor_id,operador_id,fecha_ruta,estado,
                 distancia_estimada_km,duracion_estimada_min)
                VALUES (:c,:v,:d,:o,:f,'PLANIFICADA',:km,:min)''',
                {'c':codigo,'v':vehiculo_id,'d':conductor_id,'o':operador_id,
                 'f':fecha,'km':distancia_km,'min':duracion_min},cn)
            ruta_id=r.lastrowid
            inicio=datetime.combine(fecha,datetime.strptime('09:00','%H:%M').time())
            for i,pid in enumerate(comp['pedidos'],1):
                self.db.ejecutar('''INSERT INTO parada_ruta
                  (ruta_id,pedido_id,orden_parada,estado,hora_prevista)
                  VALUES (:r,:p,:i,'PENDIENTE',:h)''',
                  {'r':ruta_id,'p':pid,'i':i,'h':inicio+timedelta(minutes=round(duracion_min*i/len(comp['pedidos'])))},cn)
                self.repo.cambiar_estado(pid,'RUTA_ASIGNADA','RUTEO',operador_id,cn)
            return {'ruta_id':ruta_id,'codigo_ruta':codigo,'pedidos':comp['pedidos']}

    def iniciar_recorrido(self, ruta_id:int, conductor_id:int) -> dict:
        with self.db.engine.begin() as cn:
            self.repo.validar_empleado(conductor_id,('CONDUCTOR',),cn)
            ruta=self.repo.ruta(ruta_id,cn)
            if not ruta or ruta['estado']!='PLANIFICADA' or ruta['conductor_id']!=conductor_id:
                raise ReglaNegocioError('Ruta inexistente, ya iniciada o conductor no asignado.')
            self.db.ejecutar("UPDATE ruta SET estado='EN_CURSO' WHERE ruta_id=:r",{'r':ruta_id},cn)
            self.db.ejecutar("UPDATE parada_ruta SET estado='EN_CAMINO' WHERE ruta_id=:r AND estado='PENDIENTE'",{'r':ruta_id},cn)
            paradas=self.db.varios('SELECT pedido_id FROM parada_ruta WHERE ruta_id=:r',{'r':ruta_id},cn)
            for parada in paradas:
                self.repo.cambiar_estado(parada['pedido_id'],'EN_RUTA','TRANSPORTISTA',conductor_id,cn)
            return {'ruta_id':ruta_id,'estado':'EN_CURSO','pedidos':len(paradas)}


class ServicioEntrega:
    def __init__(self, repo:RepositorioRipley):
        self.repo,self.db=repo,repo.db

    @staticmethod
    def distancia_m(lat1:float,lon1:float,lat2:float,lon2:float)->float:
        R=6371000.0
        dlat=radians(lat2-lat1); dlon=radians(lon2-lon1)
        a=sin(dlat/2)**2+cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
        return 2*R*atan2(sqrt(a),sqrt(1-a))

    def registrar_gps(self,ruta_id:int,latitud:float,longitud:float,
                    velocidad_kmh:float,senal:str='OK')->dict:
        if not -90<=latitud<=90 or not -180<=longitud<=180 or velocidad_kmh<0 or senal not in ('OK','PERDIDA'):
            raise ReglaNegocioError('Posición o estado de señal inválido.')
        with self.db.engine.begin() as cn:
            r=self.repo.ruta(ruta_id,cn)
            if not r or r['estado']!='EN_CURSO':raise ReglaNegocioError('La ruta debe estar en curso.')
            res=self.db.ejecutar('''INSERT INTO posicion_gps
                (ruta_id,vehiculo_id,fecha_hora,latitud,longitud,velocidad_kmh,senal)
                VALUES (:r,:v,:f,:lat,:lon,:vel,:s)''',
                {'r':ruta_id,'v':r['vehiculo_id'],'f':_ahora(),
                 'lat':latitud,'lon':longitud,'vel':velocidad_kmh,'s':senal},cn)
            return {'gps_id':res.lastrowid,'ruta_id':ruta_id,'senal':senal}

    def actualizar_eta(self,pedido_id:int,gps_id:int,minutos:int,trafico:str='MODERADO')->dict:
        if minutos<0 or trafico not in ('FLUIDO','MODERADO','ALTO'):
            raise ReglaNegocioError('Minutos o tráfico no permitido.')
        with self.db.engine.begin() as cn:
            r=self.db.uno('''SELECT g.gps_id FROM posicion_gps g JOIN parada_ruta p ON p.ruta_id=g.ruta_id
                WHERE p.pedido_id=:p AND g.gps_id=:g AND g.senal='OK' ''',{'p':pedido_id,'g':gps_id},cn)
            if not r:raise ReglaNegocioError('GPS no coincide con el pedido o no tiene señal.')
            prev=self.db.uno('SELECT COUNT(*) AS n FROM pronostico_eta WHERE pedido_id=:p',{'p':pedido_id},cn)
            tipo='ACTUALIZADA' if prev['n'] else 'INICIAL'
            ahora=_ahora(); estimado=ahora+timedelta(minutes=minutos)
            res=self.db.ejecutar('''INSERT INTO pronostico_eta
                (pedido_id,gps_id,fecha_calculo,hora_estimada,tipo,trafico)
                VALUES (:p,:g,:f,:h,:t,:tr)''',
                {'p':pedido_id,'g':gps_id,'f':ahora,'h':estimado,'t':tipo,'tr':trafico},cn)
            return {'eta_id':res.lastrowid,'pedido_id':pedido_id,'hora_estimada':estimado.isoformat(' '),'tipo':tipo}

    def detectar_proximidad(self,pedido_id:int,gps_id:int,radio_m:int=500)->dict:
        if radio_m<=0:raise ReglaNegocioError('Radio debe ser positivo.')
        with self.db.engine.begin() as cn:
            r=self.db.uno('''SELECT g.gps_id,g.latitud AS glat,g.longitud AS glon,g.senal,
                d.latitud AS dlat,d.longitud AS dlon,p.cliente_id
                FROM posicion_gps g JOIN parada_ruta pr ON pr.ruta_id=g.ruta_id
                JOIN pedido p ON p.pedido_id=pr.pedido_id
                JOIN direccion_entrega d ON d.direccion_id=p.direccion_id
                WHERE p.pedido_id=:p AND g.gps_id=:g''',{'p':pedido_id,'g':gps_id},cn)
            if not r or r['senal']!='OK':raise ReglaNegocioError('GPS no coincide con el pedido o señal perdida.')
            distancia=self.distancia_m(float(r['glat']),float(r['glon']),float(r['dlat']),float(r['dlon']))
            evento_calculado=EventoProximidad(0,pedido_id,radio_m,distancia)
            if not evento_calculado.dentro_del_radio():
                return {'pedido_id':pedido_id,'dentro':False,'distancia_m':round(distancia,1),'radio_m':radio_m}
            existente=self.db.uno('''SELECT proximidad_id FROM evento_proximidad
                WHERE pedido_id=:p''',{'p':pedido_id},cn)
            if existente:
                return {'pedido_id':pedido_id,'dentro':True,'distancia_m':round(distancia,1),'proximidad_id':existente['proximidad_id'],'duplicado':True}
            res=self.db.ejecutar('''INSERT INTO evento_proximidad
                (pedido_id,gps_id,fecha_hora,radio_m,distancia_m)
                VALUES (:p,:g,:f,:r,:d)''',{'p':pedido_id,'g':gps_id,'f':_ahora(),'r':radio_m,'d':distancia},cn)
            prox_id=res.lastrowid
            self.db.ejecutar('''INSERT INTO notificacion
                (pedido_id,cliente_id,proximidad_id,tipo,canal,fecha_hora,estado_envio,mensaje)
                VALUES (:p,:c,:pr,'PROXIMIDAD','APP_INTERNA',:f,'EN_APP',:m)''',
                {'p':pedido_id,'c':r['cliente_id'],'pr':prox_id,'f':_ahora(),
                 'm':'Tu pedido Ripley está cerca del domicilio.'},cn)
            return {'pedido_id':pedido_id,'dentro':True,'distancia_m':round(distancia,1),'proximidad_id':prox_id}

    def marcar_domicilio(self,pedido_id:int,conductor_id:int)->dict:
        with self.db.engine.begin() as cn:
            stop=self.db.uno('''SELECT pr.parada_id,p.estado,r.conductor_id FROM parada_ruta pr
                 JOIN ruta r ON r.ruta_id=pr.ruta_id JOIN pedido p ON p.pedido_id=pr.pedido_id
                 WHERE pr.pedido_id=:p AND r.estado='EN_CURSO'
                 ORDER BY pr.parada_id DESC LIMIT 1''',{'p':pedido_id},cn)
            if not stop or stop['conductor_id']!=conductor_id or stop['estado']!='EN_RUTA':
                raise ReglaNegocioError('Pedido no está en reparto o conductor incorrecto.')
            self.repo.cambiar_estado(pedido_id,'EN_DOMICILIO','TRANSPORTISTA',conductor_id,cn)
            return {'pedido_id':pedido_id,'estado':'EN_DOMICILIO'}

    def registrar_entrega(self,pedido_id:int,conductor_id:int,resultado:str='EXITOSA',motivo_falla:str='')->dict:
        if resultado not in ('EXITOSA','FALLIDA'):
            raise ReglaNegocioError('Resultado inválido.')
        if resultado=='FALLIDA' and not motivo_falla.strip():
            raise ReglaNegocioError('Una entrega fallida debe registrar el motivo.')
        with self.db.engine.begin() as cn:
            stop=self.db.uno('''SELECT pr.parada_id,p.cliente_id,p.estado,r.conductor_id FROM parada_ruta pr
                JOIN ruta r ON r.ruta_id=pr.ruta_id JOIN pedido p ON p.pedido_id=pr.pedido_id
                WHERE pr.pedido_id=:p AND r.estado='EN_CURSO'
                ORDER BY pr.parada_id DESC LIMIT 1''',{'p':pedido_id},cn)
            if not stop or stop['conductor_id']!=conductor_id or stop['estado']!='EN_DOMICILIO':
                raise ReglaNegocioError('Confirme llegada a domicilio con el conductor asignado.')
            previo=self.db.uno('SELECT entrega_id FROM entrega WHERE parada_id=:pa',{'pa':stop['parada_id']},cn)
            if previo:raise ReglaNegocioError('Ya se registró la entrega de esta parada.')
            intento=self.db.uno('SELECT COALESCE(MAX(intento),0)+1 AS n FROM entrega WHERE pedido_id=:p',{'p':pedido_id},cn)['n']
            now=_ahora()
            res=self.db.ejecutar('''INSERT INTO entrega
                (pedido_id,parada_id,conductor_id,intento,hora_real,resultado,motivo_falla)
                VALUES (:p,:pa,:c,:i,:f,:r,:m)''',
                {'p':pedido_id,'pa':stop['parada_id'],'c':conductor_id,'i':intento,'f':now,
                 'r':resultado,'m':motivo_falla.strip() if resultado=='FALLIDA' else None},cn)
            exito=Entrega(0,pedido_id,resultado,motivo_falla or None).fue_exitosa()
            self.db.ejecutar('UPDATE parada_ruta SET estado=:e WHERE parada_id=:p',
                            {'e':'COMPLETADA' if exito else 'FALLIDA','p':stop['parada_id']},cn)
            self.repo.cambiar_estado(pedido_id,'ENTREGADO' if exito else 'NO_CONCRETADO',
                                     'TRANSPORTISTA',conductor_id,cn)
            self.db.ejecutar('''INSERT INTO notificacion
                (pedido_id,cliente_id,proximidad_id,tipo,canal,fecha_hora,estado_envio,mensaje)
                VALUES (:p,:c,NULL,:t,'APP_INTERNA',:f,'EN_APP',:m)''',
                {'p':pedido_id,'c':stop['cliente_id'],'t':'ENTREGA_CONFIRMADA' if exito else 'REPROGRAMACION',
                 'f':now,'m':'Entrega de Ripley confirmada.' if exito else 'No se concretó la entrega; debe coordinarse un nuevo intento.'},cn)
            if not exito:
                self.db.ejecutar('''INSERT INTO reprogramacion
                    (entrega_id,pedido_id,nueva_fecha,motivo,estado)
                    VALUES (:e,:p,:f,:m,'PENDIENTE')''',
                    {'e':res.lastrowid,'p':pedido_id,'f':(now+timedelta(days=1)).date(),
                     'm':motivo_falla.strip()},cn)
            return {'entrega_id':res.lastrowid,'pedido_id':pedido_id,'resultado':resultado}

    def consultar_seguimiento(self,pedido_id:int)->dict:
        p=self.db.uno('''SELECT p.pedido_id,p.codigo_pedido,p.estado,c.nombre AS cliente,
            d.direccion,d.distrito FROM pedido p
            JOIN cliente c ON c.cliente_id=p.cliente_id
            JOIN direccion_entrega d ON d.direccion_id=p.direccion_id
            WHERE p.pedido_id=:p''',{'p':pedido_id})
        if not p:raise ReglaNegocioError('Pedido no encontrado.')
        p['eta_vigente']=self.db.uno('''SELECT hora_estimada,tipo,trafico FROM pronostico_eta
            WHERE pedido_id=:p ORDER BY fecha_calculo DESC,eta_id DESC LIMIT 1''',{'p':pedido_id})
        p['notificaciones']=self.db.varios('''SELECT tipo,canal,estado_envio,fecha_hora
            FROM notificacion WHERE pedido_id=:p ORDER BY fecha_hora DESC,notificacion_id DESC LIMIT 5''',{'p':pedido_id})
        p['entrega']=self.db.uno('''SELECT resultado,hora_real,motivo_falla FROM entrega
            WHERE pedido_id=:p ORDER BY entrega_id DESC LIMIT 1''',{'p':pedido_id})
        return p


class ServicioCatalogo:
    def __init__(self, repo:RepositorioRipley):
        self.repo,self.db=repo,repo.db

    def consultar_vehiculos(self)->list[dict]:
        return self.db.varios('SELECT * FROM vehiculo ORDER BY vehiculo_id')

    def crear_vehiculo(self,placa:str,tipo:str,capacidad_kg:float,capacidad_m3:float)->dict:
        if not placa.strip() or not tipo.strip() or capacidad_kg<=0 or capacidad_m3<=0:
            raise ReglaNegocioError('Datos del vehículo inválidos.')
        with self.db.engine.begin() as cn:
            res=self.db.ejecutar('''INSERT INTO vehiculo
                (placa,tipo,capacidad_kg,capacidad_m3,disponible)
                VALUES (:p,:t,:kg,:m3,1)''',
                {'p':placa.strip().upper(),'t':tipo.strip(),'kg':capacidad_kg,'m3':capacidad_m3},cn)
            return {'vehiculo_id':res.lastrowid,'placa':placa.strip().upper()}

    def actualizar_vehiculo(self,vehiculo_id:int,capacidad_kg:float,capacidad_m3:float,disponible:bool)->dict:
        if capacidad_kg<=0 or capacidad_m3<=0:
            raise ReglaNegocioError('Capacidades deben ser positivas.')
        with self.db.engine.begin() as cn:
            v=self.repo.vehiculo(vehiculo_id,cn)
            if not v:raise ReglaNegocioError('Vehículo no encontrado.')
            self.db.ejecutar('''UPDATE vehiculo SET capacidad_kg=:kg,capacidad_m3=:m3,
                disponible=:d WHERE vehiculo_id=:v''',
                {'kg':capacidad_kg,'m3':capacidad_m3,'d':int(disponible),'v':vehiculo_id},cn)
            return {'vehiculo_id':vehiculo_id,'actualizado':True}

    def eliminar_vehiculo(self,vehiculo_id:int)->dict:
        with self.db.engine.begin() as cn:
            uso=self.db.uno('SELECT COUNT(*) AS n FROM ruta WHERE vehiculo_id=:v',{'v':vehiculo_id},cn)['n']
            if uso:raise ReglaNegocioError('No se puede borrar un vehículo con rutas asociadas.')
            r=self.db.ejecutar('DELETE FROM vehiculo WHERE vehiculo_id=:v',{'v':vehiculo_id},cn)
            if not r.rowcount:raise ReglaNegocioError('Vehículo no encontrado.')
            return {'vehiculo_id':vehiculo_id,'eliminado':True}
