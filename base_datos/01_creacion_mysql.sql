-- RIPLEY / ADS LAB 08. Esquema MySQL 8.0.16+ (InnoDB).
-- IMPORTANTE: el script reinicia las tablas de ripley_db; usar una BD de prácticas.
CREATE DATABASE IF NOT EXISTS ripley_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE ripley_db;
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS historial_estado;
DROP TABLE IF EXISTS reprogramacion;
DROP TABLE IF EXISTS entrega;
DROP TABLE IF EXISTS notificacion;
DROP TABLE IF EXISTS evento_proximidad;
DROP TABLE IF EXISTS pronostico_eta;
DROP TABLE IF EXISTS posicion_gps;
DROP TABLE IF EXISTS historial_ruta;
DROP TABLE IF EXISTS parada_ruta;
DROP TABLE IF EXISTS ruta;
DROP TABLE IF EXISTS vehiculo;
DROP TABLE IF EXISTS incidencia_packing;
DROP TABLE IF EXISTS validacion_packing;
DROP TABLE IF EXISTS unidad_pedido;
DROP TABLE IF EXISTS detalle_pedido;
DROP TABLE IF EXISTS pedido;
DROP TABLE IF EXISTS empleado;
DROP TABLE IF EXISTS producto;
DROP TABLE IF EXISTS direccion_entrega;
DROP TABLE IF EXISTS cliente;


SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE cliente (
  cliente_id INT AUTO_INCREMENT PRIMARY KEY,
  nombre TEXT NOT NULL,
  email VARCHAR(255) NOT NULL UNIQUE,
  telefono TEXT,
  fecha_registro TEXT NOT NULL
) ENGINE=InnoDB;

CREATE TABLE direccion_entrega (
  direccion_id INT AUTO_INCREMENT PRIMARY KEY,
  cliente_id INT NOT NULL,
  direccion TEXT NOT NULL,
  distrito TEXT NOT NULL,
  latitud DOUBLE NOT NULL CHECK(latitud BETWEEN -90 AND 90),
  longitud DOUBLE NOT NULL CHECK(longitud BETWEEN -180 AND 180),
  referencia TEXT,
  FOREIGN KEY (cliente_id) REFERENCES cliente(cliente_id)
) ENGINE=InnoDB;

CREATE TABLE producto (
  sku VARCHAR(50) PRIMARY KEY,
  nombre TEXT NOT NULL,
  marca TEXT NOT NULL,
  modelo TEXT NOT NULL,
  categoria TEXT NOT NULL,
  peso_kg DOUBLE NOT NULL CHECK(peso_kg > 0),
  volumen_m3 DOUBLE NOT NULL CHECK(volumen_m3 > 0)
) ENGINE=InnoDB;

CREATE TABLE empleado (
  empleado_id INT AUTO_INCREMENT PRIMARY KEY,
  nombre TEXT NOT NULL,
  rol TEXT NOT NULL CHECK(rol IN ('OPERARIO_PACKING','SUPERVISOR_PACKING','OPERADOR_LOGISTICO','CONDUCTOR')),
  turno TEXT,
  activo INT NOT NULL DEFAULT 1 CHECK(activo IN (0,1))
) ENGINE=InnoDB;

CREATE TABLE pedido (
  pedido_id INT AUTO_INCREMENT PRIMARY KEY,
  codigo_pedido VARCHAR(50) NOT NULL UNIQUE,
  cliente_id INT NOT NULL,
  direccion_id INT NOT NULL,
  fecha_pedido TEXT NOT NULL,
  canal TEXT NOT NULL CHECK(canal IN ('WEB','APP')),
  estado VARCHAR(30) NOT NULL CHECK(estado IN ('EN_PACKING','PACKING_BLOQUEADO','VALIDADO','RUTA_ASIGNADA','EN_RUTA','EN_DOMICILIO','ENTREGADO','NO_CONCRETADO')),
  fecha_prometida TEXT NOT NULL,
  FOREIGN KEY (cliente_id) REFERENCES cliente(cliente_id),
  FOREIGN KEY (direccion_id) REFERENCES direccion_entrega(direccion_id)
) ENGINE=InnoDB;

CREATE TABLE detalle_pedido (
  detalle_id INT AUTO_INCREMENT PRIMARY KEY,
  pedido_id INT NOT NULL,
  sku VARCHAR(50) NOT NULL,
  cantidad INT NOT NULL CHECK(cantidad > 0),
  precio_unitario DOUBLE NOT NULL CHECK(precio_unitario >= 0),
  UNIQUE(pedido_id, sku),
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id),
  FOREIGN KEY (sku) REFERENCES producto(sku)
) ENGINE=InnoDB;

CREATE TABLE unidad_pedido (
  unidad_id INT AUTO_INCREMENT PRIMARY KEY,
  detalle_id INT NOT NULL,
  numero_unidad INT NOT NULL CHECK(numero_unidad > 0),
  serie_esperada VARCHAR(100) NOT NULL UNIQUE,
  estado_validacion VARCHAR(20) NOT NULL CHECK(estado_validacion IN ('PENDIENTE','VALIDADA','BLOQUEADA')),
  UNIQUE(detalle_id, numero_unidad),
  FOREIGN KEY (detalle_id) REFERENCES detalle_pedido(detalle_id)
) ENGINE=InnoDB;

CREATE TABLE validacion_packing (
  validacion_id INT AUTO_INCREMENT PRIMARY KEY,
  unidad_id INT NOT NULL,
  operario_id INT NOT NULL,
  fecha_hora VARCHAR(30) NOT NULL,
  metodo TEXT NOT NULL CHECK(metodo IN ('ESCANEO','IMAGEN','MANUAL')),
  sku_leido TEXT,
  serie_leida TEXT,
  resultado VARCHAR(20) NOT NULL CHECK(resultado IN ('CORRECTO','INCORRECTO','NO_LEIDO')),
  FOREIGN KEY (unidad_id) REFERENCES unidad_pedido(unidad_id),
  FOREIGN KEY (operario_id) REFERENCES empleado(empleado_id)
) ENGINE=InnoDB;

CREATE TABLE incidencia_packing (
  incidencia_id INT AUTO_INCREMENT PRIMARY KEY,
  validacion_id INT NOT NULL UNIQUE,
  tipo TEXT NOT NULL CHECK(tipo IN ('CODIGO_ILEGIBLE','SKU_INCORRECTO','SERIE_INCORRECTA')),
  descripcion TEXT NOT NULL,
  estado VARCHAR(30) NOT NULL CHECK(estado IN ('PENDIENTE','RESUELTA')),
  supervisor_id INT,
  fecha_resolucion TEXT,
  FOREIGN KEY (validacion_id) REFERENCES validacion_packing(validacion_id),
  FOREIGN KEY (supervisor_id) REFERENCES empleado(empleado_id)
) ENGINE=InnoDB;

CREATE TABLE vehiculo (
  vehiculo_id INT AUTO_INCREMENT PRIMARY KEY,
  placa VARCHAR(20) NOT NULL UNIQUE,
  tipo TEXT NOT NULL,
  capacidad_kg DOUBLE NOT NULL CHECK(capacidad_kg > 0),
  capacidad_m3 DOUBLE NOT NULL CHECK(capacidad_m3 > 0),
  disponible INT NOT NULL CHECK(disponible IN (0,1))
) ENGINE=InnoDB;

CREATE TABLE ruta (
  ruta_id INT AUTO_INCREMENT PRIMARY KEY,
  codigo_ruta VARCHAR(50) NOT NULL UNIQUE,
  vehiculo_id INT NOT NULL,
  conductor_id INT NOT NULL,
  operador_id INT NOT NULL,
  fecha_ruta VARCHAR(30) NOT NULL,
  estado VARCHAR(30) NOT NULL CHECK(estado IN ('PLANIFICADA','EN_CURSO','FINALIZADA')),
  distancia_estimada_km DOUBLE NOT NULL CHECK(distancia_estimada_km >= 0),
  duracion_estimada_min INT NOT NULL CHECK(duracion_estimada_min > 0),
  FOREIGN KEY (vehiculo_id) REFERENCES vehiculo(vehiculo_id),
  FOREIGN KEY (conductor_id) REFERENCES empleado(empleado_id),
  FOREIGN KEY (operador_id) REFERENCES empleado(empleado_id)
) ENGINE=InnoDB;

CREATE TABLE parada_ruta (
  parada_id INT AUTO_INCREMENT PRIMARY KEY,
  ruta_id INT NOT NULL,
  pedido_id INT NOT NULL,
  orden_parada INT NOT NULL CHECK(orden_parada > 0),
  estado VARCHAR(30) NOT NULL CHECK(estado IN ('PENDIENTE','EN_CAMINO','COMPLETADA','FALLIDA')),
  hora_prevista TEXT NOT NULL,
  UNIQUE(ruta_id, orden_parada),
  UNIQUE(ruta_id, pedido_id),
  FOREIGN KEY (ruta_id) REFERENCES ruta(ruta_id),
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id)
) ENGINE=InnoDB;

CREATE TABLE historial_ruta (
  historial_ruta_id INT AUTO_INCREMENT PRIMARY KEY,
  ruta_id INT NOT NULL,
  fecha_hora VARCHAR(30) NOT NULL,
  motivo TEXT NOT NULL,
  distancia_anterior_km DOUBLE,
  distancia_nueva_km DOUBLE,
  operador_id INT NOT NULL,
  FOREIGN KEY (ruta_id) REFERENCES ruta(ruta_id),
  FOREIGN KEY (operador_id) REFERENCES empleado(empleado_id)
) ENGINE=InnoDB;

CREATE TABLE posicion_gps (
  gps_id INT AUTO_INCREMENT PRIMARY KEY,
  ruta_id INT NOT NULL,
  vehiculo_id INT NOT NULL,
  fecha_hora VARCHAR(30) NOT NULL,
  latitud DOUBLE NOT NULL CHECK(latitud BETWEEN -90 AND 90),
  longitud DOUBLE NOT NULL CHECK(longitud BETWEEN -180 AND 180),
  velocidad_kmh DOUBLE CHECK(velocidad_kmh >= 0),
  senal TEXT NOT NULL CHECK(senal IN ('OK','PERDIDA')),
  FOREIGN KEY (ruta_id) REFERENCES ruta(ruta_id),
  FOREIGN KEY (vehiculo_id) REFERENCES vehiculo(vehiculo_id)
) ENGINE=InnoDB;

CREATE TABLE pronostico_eta (
  eta_id INT AUTO_INCREMENT PRIMARY KEY,
  pedido_id INT NOT NULL,
  gps_id INT,
  fecha_calculo VARCHAR(30) NOT NULL,
  hora_estimada TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK(tipo IN ('INICIAL','ACTUALIZADA')),
  trafico TEXT NOT NULL CHECK(trafico IN ('FLUIDO','MODERADO','ALTO')),
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id),
  FOREIGN KEY (gps_id) REFERENCES posicion_gps(gps_id)
) ENGINE=InnoDB;

CREATE TABLE evento_proximidad (
  proximidad_id INT AUTO_INCREMENT PRIMARY KEY,
  pedido_id INT NOT NULL,
  gps_id INT NOT NULL,
  fecha_hora VARCHAR(30) NOT NULL,
  radio_m INT NOT NULL CHECK(radio_m > 0),
  distancia_m DOUBLE NOT NULL CHECK(distancia_m >= 0),
  CHECK(distancia_m <= radio_m),
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id),
  FOREIGN KEY (gps_id) REFERENCES posicion_gps(gps_id)
) ENGINE=InnoDB;

CREATE TABLE notificacion (
  notificacion_id INT AUTO_INCREMENT PRIMARY KEY,
  pedido_id INT NOT NULL,
  cliente_id INT NOT NULL,
  proximidad_id INT,
  tipo TEXT NOT NULL CHECK(tipo IN ('PROXIMIDAD','ENTREGA_CONFIRMADA','REPROGRAMACION')),
  canal TEXT NOT NULL CHECK(canal IN ('APP_PUSH','APP_INTERNA')),
  fecha_hora VARCHAR(30) NOT NULL,
  estado_envio TEXT NOT NULL CHECK(estado_envio IN ('ENVIADA','EN_APP','FALLIDA')),
  mensaje TEXT NOT NULL,
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id),
  FOREIGN KEY (cliente_id) REFERENCES cliente(cliente_id),
  FOREIGN KEY (proximidad_id) REFERENCES evento_proximidad(proximidad_id)
) ENGINE=InnoDB;

CREATE TABLE entrega (
  entrega_id INT AUTO_INCREMENT PRIMARY KEY,
  pedido_id INT NOT NULL,
  parada_id INT NOT NULL UNIQUE,
  conductor_id INT NOT NULL,
  intento INT NOT NULL CHECK(intento > 0),
  hora_real TEXT NOT NULL,
  resultado VARCHAR(20) NOT NULL CHECK(resultado IN ('EXITOSA','FALLIDA')),
  motivo_falla TEXT,
  UNIQUE(pedido_id, intento),
  CHECK((resultado='EXITOSA' AND motivo_falla IS NULL) OR (resultado='FALLIDA' AND motivo_falla IS NOT NULL)),
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id),
  FOREIGN KEY (parada_id) REFERENCES parada_ruta(parada_id),
  FOREIGN KEY (conductor_id) REFERENCES empleado(empleado_id)
) ENGINE=InnoDB;

CREATE TABLE reprogramacion (
  reprogramacion_id INT AUTO_INCREMENT PRIMARY KEY,
  entrega_id INT NOT NULL UNIQUE,
  pedido_id INT NOT NULL,
  nueva_fecha TEXT NOT NULL,
  motivo TEXT NOT NULL,
  estado VARCHAR(30) NOT NULL CHECK(estado IN ('PENDIENTE','CONFIRMADA','CANCELADA')),
  FOREIGN KEY (entrega_id) REFERENCES entrega(entrega_id),
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id)
) ENGINE=InnoDB;

CREATE TABLE historial_estado (
  historial_id INT AUTO_INCREMENT PRIMARY KEY,
  pedido_id INT NOT NULL,
  empleado_id INT,
  estado_anterior TEXT,
  estado_nuevo TEXT NOT NULL,
  fecha_hora VARCHAR(30) NOT NULL,
  origen TEXT NOT NULL CHECK(origen IN ('PACKING','RUTEO','GPS','TRANSPORTISTA','SISTEMA')),
  FOREIGN KEY (pedido_id) REFERENCES pedido(pedido_id),
  FOREIGN KEY (empleado_id) REFERENCES empleado(empleado_id)
) ENGINE=InnoDB;

CREATE INDEX ix_pedido_cliente_id ON pedido (cliente_id);
CREATE INDEX ix_pedido_direccion_id ON pedido (direccion_id);
CREATE INDEX ix_pedido_estado ON pedido (estado);
CREATE INDEX ix_detalle_pedido_pedido_id ON detalle_pedido (pedido_id);
CREATE INDEX ix_detalle_pedido_sku ON detalle_pedido (sku);
CREATE INDEX ix_unidad_pedido_detalle_id ON unidad_pedido (detalle_id);
CREATE INDEX ix_unidad_pedido_estado_validacion ON unidad_pedido (estado_validacion);
CREATE INDEX ix_validacion_packing_unidad_id ON validacion_packing (unidad_id);
CREATE INDEX ix_validacion_packing_operario_id ON validacion_packing (operario_id);
CREATE INDEX ix_incidencia_packing_supervisor_id ON incidencia_packing (supervisor_id);
CREATE INDEX ix_incidencia_packing_estado ON incidencia_packing (estado);
CREATE INDEX ix_ruta_fecha_ruta ON ruta (fecha_ruta);
CREATE INDEX ix_ruta_vehiculo_id ON ruta (vehiculo_id);
CREATE INDEX ix_ruta_conductor_id ON ruta (conductor_id);
CREATE INDEX ix_parada_ruta_pedido_id ON parada_ruta (pedido_id);
CREATE INDEX ix_parada_ruta_ruta_id ON parada_ruta (ruta_id);
CREATE INDEX ix_posicion_gps_ruta_id ON posicion_gps (ruta_id);
CREATE INDEX ix_posicion_gps_vehiculo_id ON posicion_gps (vehiculo_id);
CREATE INDEX ix_posicion_gps_fecha_hora ON posicion_gps (fecha_hora);
CREATE INDEX ix_pronostico_eta_pedido_id ON pronostico_eta (pedido_id);
CREATE INDEX ix_pronostico_eta_fecha_calculo ON pronostico_eta (fecha_calculo);
CREATE INDEX ix_evento_proximidad_pedido_id ON evento_proximidad (pedido_id);
CREATE INDEX ix_notificacion_pedido_id ON notificacion (pedido_id);
CREATE INDEX ix_notificacion_cliente_id ON notificacion (cliente_id);
CREATE INDEX ix_entrega_pedido_id ON entrega (pedido_id);
CREATE INDEX ix_entrega_resultado ON entrega (resultado);
CREATE INDEX ix_reprogramacion_pedido_id ON reprogramacion (pedido_id);
CREATE INDEX ix_historial_estado_pedido_id ON historial_estado (pedido_id);
CREATE INDEX ix_historial_estado_fecha_hora ON historial_estado (fecha_hora);
