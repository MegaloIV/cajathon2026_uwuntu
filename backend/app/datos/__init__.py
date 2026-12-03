"""Carga de datos al arrancar: catálogo DuckDB, Parquet y fallback offline. Dueño: Jeffry.

Arma el `ContextoDatos` que usa el motor. Nunca lee datos en medio de una petición crítica.
"""
