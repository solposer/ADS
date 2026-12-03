"""Entidades de negocio del DCD del Laboratorio 08.

Las entidades son objetos de dominio en memoria. Su persistencia se realiza
exclusivamente mediante RepositorioRipley/BaseDatos (tablas MySQL del Lab 07).
Las validaciones locales aqui no sustituyen las restricciones SQL.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Cliente:
    cliente_id: int
    nombre: str
    email: str
    telefono: str = ''

    def tiene_contacto(self) -> bool:
        return bool(self.email.strip() or self.telefono.strip())


@dataclass(frozen=True)
class DireccionEntrega:
    direccion_id: int
    cliente_id: int
    direccion: str
    latitud: float
    longitud: float

    def coordenadas(self) -> tuple[float, float]:
        return (self.latitud, self.longitud)


@dataclass(frozen=True)
class Producto:
    sku: str
    nombre: str
    peso_kg: float
    volumen_m3: float

    def volumen_total(self, cantidad: int) -> float:
        return self.volumen_m3 * cantidad


@dataclass(frozen=True)
class Empleado:
    empleado_id: int
    nombre: str
    rol: str
    activo: bool

    def tiene_rol(self, rol: str) -> bool:
        return self.activo and self.rol == rol


@dataclass(frozen=True)
class Pedido:
    pedido_id: int
    codigo_pedido: str
    cliente_id: int
    estado: str

    def puede_asignarse(self) -> bool:
        return self.estado == 'VALIDADO'


@dataclass(frozen=True)
class DetallePedido:
    detalle_id: int
    pedido_id: int
    sku: str
    cantidad: int
    precio_unitario: float

    def subtotal(self) -> float:
        return self.cantidad * self.precio_unitario


@dataclass(frozen=True)
class UnidadPedido:
    unidad_id: int
    sku_esperado: str
    serie_esperada: str
    estado_validacion: str

    def coincide(self, sku: str, serie: str) -> bool:
        return sku.strip() == self.sku_esperado and serie.strip() == self.serie_esperada


@dataclass(frozen=True)
class ValidacionPacking:
    validacion_id: int
    unidad_id: int
    resultado: str
    metodo: str

    def es_correcta(self) -> bool:
        return self.resultado == 'CORRECTO'


@dataclass(frozen=True)
class IncidenciaPacking:
    incidencia_id: int
    validacion_id: int
    tipo: str
    estado: str

    def esta_pendiente(self) -> bool:
        return self.estado == 'PENDIENTE'


@dataclass(frozen=True)
class Vehiculo:
    vehiculo_id: int
    placa: str
    capacidad_kg: float
    capacidad_m3: float
    disponible: bool

    def soporta_carga(self, peso_kg: float, volumen_m3: float) -> bool:
        return self.disponible and 0 <= peso_kg <= self.capacidad_kg and 0 <= volumen_m3 <= self.capacidad_m3


@dataclass(frozen=True)
class Ruta:
    ruta_id: int
    vehiculo_id: int
    conductor_id: int
    estado: str

    def esta_en_curso(self) -> bool:
        return self.estado == 'EN_CURSO'


@dataclass(frozen=True)
class ParadaRuta:
    parada_id: int
    ruta_id: int
    pedido_id: int
    estado: str

    def fue_atendida(self) -> bool:
        return self.estado in ('COMPLETADA', 'FALLIDA')


@dataclass(frozen=True)
class HistorialRuta:
    historial_ruta_id: int
    ruta_id: int
    motivo: str

    def fue_recalculo(self) -> bool:
        return bool(self.motivo.strip())


@dataclass(frozen=True)
class PosicionGPS:
    gps_id: int
    ruta_id: int
    latitud: float
    longitud: float
    senal: str

    def tiene_senal(self) -> bool:
        return self.senal == 'OK'


@dataclass(frozen=True)
class PronosticoETA:
    eta_id: int
    pedido_id: int
    hora_estimada: str
    tipo: str

    def es_actualizacion(self) -> bool:
        return self.tipo == 'ACTUALIZADA'


@dataclass(frozen=True)
class EventoProximidad:
    proximidad_id: int
    pedido_id: int
    radio_m: int
    distancia_m: float

    def dentro_del_radio(self) -> bool:
        return self.radio_m > 0 and 0 <= self.distancia_m <= self.radio_m


@dataclass(frozen=True)
class Notificacion:
    notificacion_id: int
    pedido_id: int
    tipo: str
    estado_envio: str

    def fue_enviada(self) -> bool:
        return self.estado_envio in ('ENVIADA', 'EN_APP')


@dataclass(frozen=True)
class Entrega:
    entrega_id: int
    pedido_id: int
    resultado: str
    motivo_falla: str | None = None

    def fue_exitosa(self) -> bool:
        return self.resultado == 'EXITOSA'


@dataclass(frozen=True)
class Reprogramacion:
    reprogramacion_id: int
    entrega_id: int
    estado: str

    def esta_pendiente(self) -> bool:
        return self.estado == 'PENDIENTE'


@dataclass(frozen=True)
class HistorialEstado:
    historial_id: int
    pedido_id: int
    estado_anterior: str | None
    estado_nuevo: str

    def es_transicion(self) -> bool:
        return self.estado_anterior != self.estado_nuevo
