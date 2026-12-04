/*
 * Límites reales de los distritos de La Libertad (IGN vía HDX COD-AB, y Alto Trujillo de
 * OpenStreetMap), simplificados sin abrir huecos entre vecinos. Viven en `public/maps/`
 * para que el mapa funcione sin internet y no pesen en el paquete de la app.
 */

type Ring = [number, number][];
type Geometry =
  { type: "Polygon"; coordinates: Ring[] } | { type: "MultiPolygon"; coordinates: Ring[][] };
type DistrictCollection = {
  features: { properties: { zone: string }; geometry: Geometry }[];
};

export type DistrictShape = { zone: string; polygons: Ring[][] };

const URL = `${import.meta.env.BASE_URL}maps/la-libertad-distritos.geojson`;
let cache: Promise<DistrictShape[]> | null = null;

/** Polígonos de cada distrito (lon, lat). Se descargan una sola vez. */
export function loadDistrictShapes(): Promise<DistrictShape[]> {
  cache ??= fetch(URL)
    .then((r) => {
      if (!r.ok) throw new Error(`No se pudo cargar el mapa (${r.status})`);
      return r.json() as Promise<DistrictCollection>;
    })
    .then((data) =>
      data.features.map((f) => ({
        zone: f.properties.zone,
        polygons: f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates,
      })),
    )
    .catch((error: unknown) => {
      cache = null;
      throw error;
    });
  return cache;
}
