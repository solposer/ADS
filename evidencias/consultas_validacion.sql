-- Consultas de evidencia para el Laboratorio 10 (SQLite y MySQL).
SELECT SUBSTR(r.fecha_ruta,1,4) AS anio, COUNT(*) AS pedidos, COUNT(DISTINCT r.ruta_id) AS rutas
FROM parada_ruta pa JOIN ruta r ON r.ruta_id=pa.ruta_id JOIN pedido p ON p.pedido_id=pa.pedido_id
WHERE p.codigo_pedido LIKE 'L10-DUMMY-%' GROUP BY SUBSTR(r.fecha_ruta,1,4) ORDER BY anio;
SELECT ejecucion_id,fecha_hora,origen,metricas_json FROM ejecucion_analitica ORDER BY fecha_hora DESC;
SELECT recomendacion_id,ejecucion_id,fecha_hora,herramienta,referencia,entrada_json,resultado_json FROM recomendacion_analitica ORDER BY recomendacion_id;
