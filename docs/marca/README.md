# Marca: Crediflow

Logo de la app, con los colores de la Caja que ya usa el frontend (`--brand` en `frontend/src/index.css`).

| Archivo | Para qué |
| --- | --- |
| `crediflow-icono-512.png` | Ícono solo (512 × 512): favicon, ícono de la app, perfil |
| `crediflow-logo.png` | Logo horizontal para fondo blanco |
| `crediflow-logo-oscuro.png` | Logo horizontal para fondo oscuro |
| `crediflow-logo-sobre-rojo.png` | Logo horizontal para fondo rojo (ícono y «credi» en blanco, «flow» en amarillo) |

Todos tienen fondo transparente y 200 px de alto los horizontales.

**Vectores (SVG):** `crediflow-icono.svg`, `crediflow-logo.svg`, `crediflow-logo-oscuro.svg` y `crediflow-logo-sobre-rojo.svg`, con las mismas medidas. El ícono está medido del PNG de 512 px (esquina de radio 144, «C» de radio 117,8 y trazo 65,7 con puntas redondas a ±52°, sol de radio 35,6) y las letras salen de Bricolage Grotesque 700 convertidas a trazos. En el frontend, el logo animado es `CrediflowLogo` (`frontend/src/components/CrediflowLogo.tsx`), con los trazos en `frontend/src/lib/crediflowLogo.ts`.

- **Ícono:** una «C» de crédito y de ciclo, con el sol de la temporada en la abertura.
- **Colores:** rojo `#E81F0E`, amarillo `#FFC20E`, texto `#1D1D1F`.
- **Tipografía:** Bricolage Grotesque en negrita, la de los títulos de la app, convertida a trazos.
