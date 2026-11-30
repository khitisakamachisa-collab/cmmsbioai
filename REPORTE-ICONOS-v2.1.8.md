# REPORTE — Iconos Material Symbols en Sidebar (CMMS-BioAI v2.1.8)

**Fecha:** 2026-11-30 · **Base:** v2.1.6 (`9d1929e`) · **Alcance:** solo frontend
**Entregables:** `.woff2` local + `material-symbols.css` + `Sidebar.vue` + `main.js` + este reporte

---

## 1. Lista de iconos usados (nombres exactos)

Los 14 nombres solicitados **existen todos** en Material Symbols Outlined
(verificados contra el archivo oficial de codepoints
`MaterialSymbolsOutlined[FILL,GRAD,opsz,wght].codepoints` de
github.com/google/material-design-icons). **No fue necesario sustituir ninguno.**

| # | Ítem del menú | Icono (nombre exacto) | Codepoint | Emoji anterior |
|---:|---|---|---|---|
| 1 | INICIO | `home` | `e9b2` | 🏠 |
| 2 | EQUIPOS | `devices` | `e326` | 🔧 |
| 3 | REPUESTOS | `settings_heart` | `f522` | 📦 |
| 4 | PROVEEDORES | `store` | `e8d1` | 🏢 |
| 5 | CONTRATOS | `contract` | `f5a0` | 📜 |
| 6 | ORDENES | `order_approve` | `f812` | 📋 |
| 7 | PREVENTIVO | `health_and_safety` | `e1d5` | 🛡️ |
| 8 | PLANIFICACION | `event_upcoming` | `f238` | 📅 |
| 9 | PREDICTIVO | `alarm` | `e855` | 🧠 |
| 10 | HISTORIAL | `history` | `e8b3` | 📂 |
| 11 | REPORTES | `monitoring` | `f190` | 📊 |
| 12 | USUARIOS | `engineering` | `ea3d` | 👥 |
| 13 | AYUDA | `help` | `e8fd` | ❓ |
| 14 | CONFIGURACION | `settings` | `e8b8` | ⚙️ |

Inserción (idéntica a la solicitada):
`<span class="sb-icon material-symbols-outlined" aria-hidden="true">home</span>`

---

## 2. Archivos descargados / generados y tamaños

| Archivo | Tamaño | Rol |
|---|---:|---|
| `frontend/public/fonts/material-symbols/material-symbols-outlined.woff2` | **3,328 bytes** | Fuente final (14 iconos) |
| Fuente variable oficial origen (`MaterialSymbolsOutlined[FILL,GRAD,opsz,wght].ttf`) | 10,744,832 bytes | Solo insumo de construcción |
| `frontend/src/assets/material-symbols.css` | 1.6 KB | `@font-face` + clase |
| `frontend/src/main.js` | +4 líneas | `import './assets/material-symbols.css'` |
| `frontend/src/components/Sidebar.vue` | 28(+)/15(−) | iconos + clase en span + 1 regla CSS |

**Nota sobre "archivos .woff2":** se entrega **un único woff2** con los 14
glifos (una fuente = un archivo). Generar 14 archivos independientes duplicaría
14 veces la infraestructura de la fuente (cmap, cabeceras) sin beneficio; el
subset único es el enfoque estándar y pesa menos.

**Cómo se generó el subset (transparencia):** la API `text=` de Google Fonts
subconjunta pero **rompe las ligaduras** (comprobado con HarfBuzz: letras como
glifos sueltos). Por eso se construyó localmente: fuente variable oficial →
instancia `opsz=24, wght=400, FILL=0, GRAD=0` → poda quirúrgica del GSUB
(4,304 ligaduras → 14) → `pyftsubset` → woff2. HarfBuzz verifica 14/14: cada
nombre se compone en **1 glifo con el nombre del icono**.

---

## 3. Confirmación de funcionamiento offline (evidencia de sandbox)

| Prueba | Resultado |
|---|---|
| `npm run build` (vite 8.3.2) | OK, 126 módulos, sin errores |
| Referencias a `fonts.googleapis.com` / `fonts.gstatic.com` / CDN en `dist/` | **0** (`grep` sobre todo el dist) |
| `index.html` | Sin `<link>` a Google (el archivo ni siquiera fue modificado) |
| Navegador headless con dominios de Google **bloqueados** (network route abort) | `document.fonts.check('18px "Material Symbols Outlined"')` = **true** |
| Registro de red durante la carga | **Solo `127.0.0.1`** (4 peticiones: HTML, CSS, woff2, favicon); cero externas |
| Ancho renderizado de los 14 spans | **24 px cada uno** → glifo cuadrado, no texto crudo (el texto "settings_heart" mediría ~110 px) |
| Ligaduras en el woff2 (HarfBuzz, sin conexión) | **14/14** nombre → 1 glifo |
| Visual (captura en ambos modos) | `EVIDENCIA-preview-sidebar-v218.png` — expandido y compacto correctos |

Además: `font-display: block` evita el destello del texto crudo mientras el
woff2 local carga, y cualquier texto ajeno a los 14 nombres degrada a letras
normales (no a huecos).

---

## 4. Restricciones cumplidas

- ❌ CDN de Google: **no usado** (fuente en `public/fonts/`, servida por Vite).
- ❌ Lógica del sidebar: **intacta** (rutas, labels, permisos, modos hidden/compact/expanded, eventos).
- ❌ Backend: **sin cambios de código** (solo `backend/versiones.txt`, el historial textual del proyecto).
- ✅ Estilo visual: mantenido (tamaño 1.15rem vía regla scoped doble-clase, color por herencia `currentColor` de `.sb-link`, alineación y modo compacto idénticos).
- ✅ Reporte con iconos, tamaños y confirmación offline: este documento.

## 5. Qué queda para tu máquina (D:\cmmsbioai)

1. Copiar el patch (ver `LEEME-PATCH-v2.1.8-MATERIAL-SYMBOLS.txt`), sin `npm install`.
2. `npm run dev` → comprobar visualmente el menú (expandido y modo "Iconos").
3. `npm run build` → sin errores.
4. Commit + push sugeridos al final del LEEME.
