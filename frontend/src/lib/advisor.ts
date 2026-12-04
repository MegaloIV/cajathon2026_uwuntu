/**
 * Cómo se nombra al asesor ante el gerente: su nombre (`perfiles.nombre`) y, si su perfil
 * no lo tiene, el id corto. Es dato del personal de la Caja, no del cliente.
 */
export function advisorLabel(name: string | null | undefined, id: string | null | undefined) {
  if (name) return name;
  return id ? `Asesor ${id.slice(0, 6)}` : null;
}
