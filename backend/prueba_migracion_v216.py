# -*- coding: utf-8 -*-
"""
CMMS-BioAI — Prueba v2.1.6: migración "eliminar estado de OT 'En Monitoreo'"
=============================================================================
Valida sobre una BD TEMPORAL (no toca cmms_bioai.db) que la migración
_migrate_eliminar_en_monitoreo() (database.py) es correcta e IDEMPOTENTE:

  1. Simula una BD legacy: agrega el estado 'En Monitoreo' al catálogo y
     2 OTs en ese estado (una con pausa técnica abierta y sin
     fecha_resolución, más un evento PREVIO en bitácora).
  2. Corre la migración (1ª vez): verifica cierre a 'Completada', sello
     R5, cierre de pausa, texto EXACTO del evento v2.1.6, historial
     previo intacto, catálogo 6→5 y estado de EQUIPO 'En Monitoreo'
     (concepto IoT distinto) SIN tocar.
  3. Vuelve a correr create_db_and_tables() (simula REINICIAR el backend)
     y la migración a mano otra vez: NO debe duplicar eventos ni dar
     error (idempotencia, requisito v2.1.6).
  4. API: GET /ordenes/estados/ → 5 estados; POST /ordenes/{id}/monitorear
     → 404 (endpoint eliminado).

Uso (Windows):
    cd D:\\cmmsbioai\\backend
    venv\\Scripts\\activate
    python prueba_migracion_v216.py

Salida esperada: lista "[OK]" y al final "OK ✓ — migración v2.1.6
idempotente (2 corridas sin duplicados)".
"""

import os
import sys
import tempfile

# ── Aislar la prueba: BD temporal (database.py crea sqlite en el cwd) ──
TMP_DIR = tempfile.mkdtemp(prefix="prueba_migracion_v216_")
os.chdir(TMP_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, select  # noqa: E402
from main import app  # noqa: E402
from database import engine, _migrate_eliminar_en_monitoreo, create_db_and_tables  # noqa: E402
from models.ordenes import EstadoOT, OrdenTrabajo, BitacoraOT  # noqa: E402
from models.equipos import Equipo  # noqa: E402
from models.estados import EstadoEquipo  # noqa: E402

TEXTO_V216 = ("Migración v2.1.6: Estado 'En Monitoreo' deprecado. "
              "OT cerrada automáticamente.")

verificaciones = []


def check(nombre, condicion, extra=""):
    estado = "OK" if condicion else "FALLO"
    verificaciones.append(condicion)
    print(f"[{estado}] {nombre}" + (f"  → {extra}" if extra and not condicion else ""))


with TestClient(app) as client:
    # ════════════════════════════════════════════════════════════
    # 0. BD nueva: catálogo limpio de 5 estados (seed v2.1.3+)
    # ════════════════════════════════════════════════════════════
    estados = client.get("/ordenes/estados/").json()
    est = {e["nombre_estado"]: e["id"] for e in estados}
    check("0. BD nueva: 5 estados y sin 'En Monitoreo'",
          len(est) == 5 and "En Monitoreo" not in est, str(list(est)))

    # ════════════════════════════════════════════════════════════
    # 1. Fabricar BD legacy: estado 'En Monitoreo' + 2 OTs en ese estado
    # ════════════════════════════════════════════════════════════
    with Session(engine) as s:
        est_mon = EstadoOT(id=6, nombre_estado="En Monitoreo", color="#16a085")
        s.add(est_mon)
        equipo = Equipo(nombre_corto="PRUEBA-MIG-V216", modelo="Test-216",
                        numero_serie="V216-TEST-001", marca="TestLab",
                        tipo_equipo="Bomba de Infusión", criticidad="Media")
        s.add(equipo)
        s.commit()
        s.refresh(equipo)

        from datetime import datetime
        fecha_b = datetime(2026, 1, 10, 15, 0, 0)

        # OT A: en monitoreo, CON pausa técnica abierta, SIN fecha_resolución,
        #       y con un evento PREVIO de bitácora (para probar que el
        #       historial no se toca).
        ot_a = OrdenTrabajo(equipo_id=equipo.id, titulo="Mesa trabada (legacy)",
                            descripcion_falla="OT legacy en monitoreo",
                            estado_id=est_mon.id, prioridad="Media",
                            en_pausa_tecnica=True, motivo_pausa="Emergencia_Clinica",
                            tiempo_pausa_acumulado=1.5)
        ot_b = OrdenTrabajo(equipo_id=equipo.id, titulo="Monitor legacy B",
                            descripcion_falla="OT legacy con sello R5 previo",
                            estado_id=est_mon.id, prioridad="Media",
                            fecha_resolucion=fecha_b)
        s.add(ot_a)
        s.add(ot_b)
        s.commit()
        s.refresh(ot_a)
        s.refresh(ot_b)
        s.add(BitacoraOT(orden_trabajo_id=ot_a.id, accion="iniciada",
                         usuario="tech", estado_anterior="Abierta",
                         estado_nuevo="En Proceso", comentario="evento previo"))
        s.commit()
        ot_a_id, ot_b_id = ot_a.id, ot_b.id

    cat6 = client.get("/ordenes/estados/").json()
    check("1. Legacy simulado: catálogo con 6 estados ('En Monitoreo' presente)",
          len(cat6) == 6 and any(e["nombre_estado"] == "En Monitoreo" for e in cat6),
          str([e["nombre_estado"] for e in cat6]))

    # ════════════════════════════════════════════════════════════
    # 2. Migración (1ª corrida)
    # ════════════════════════════════════════════════════════════
    print("-" * 66)
    _migrate_eliminar_en_monitoreo()
    print("-" * 66)

    with Session(engine) as s:
        est_map = {e.nombre_estado: e.id for e in s.exec(select(EstadoOT)).all()}
        a = s.get(OrdenTrabajo, ot_a_id)
        b = s.get(OrdenTrabajo, ot_b_id)
        evs = s.exec(select(BitacoraOT).where(
            BitacoraOT.orden_trabajo_id == ot_a_id)).all()
        evs_b = s.exec(select(BitacoraOT).where(
            BitacoraOT.orden_trabajo_id == ot_b_id)).all()

        check("2a. Ambas OTs → 'Completada'",
              est_map.get("En Monitoreo") is None
              and a.estado_id == est_map["Completada"]
              and b.estado_id == est_map["Completada"],
              f"A={a.estado_id} B={b.estado_id} cat={list(est_map)}")
        check("2b. Sello R5: OT A sin fecha_resolución recibe una",
              a.fecha_resolucion is not None, str(a.fecha_resolucion))
        check("2c. Sello R5: OT B CON fecha previa NO es sobrescrita",
              b.fecha_resolucion == fecha_b, str(b.fecha_resolucion))
        check("2d. Pausa técnica abierta de OT A queda cerrada",
              a.en_pausa_tecnica is False and a.fecha_inicio_pausa is None,
              f"en_pausa={a.en_pausa_tecnica}")
        cierre = [e for e in evs if e.accion == "cierre_automatico"]
        check("2e. Bitácora OT A: 1 evento cierre_automatico (sistema, "
              "En Monitoreo→Completada)",
              len(cierre) == 1 and cierre[0].usuario == "sistema"
              and cierre[0].estado_anterior == "En Monitoreo"
              and cierre[0].estado_nuevo == "Completada",
              str([(e.accion, e.usuario, e.estado_anterior, e.estado_nuevo) for e in evs]))
        check("2f. Texto EXACTO v2.1.6 en el comentario",
              len(cierre) == 1 and cierre[0].comentario == TEXTO_V216,
              repr(cierre[0].comentario if cierre else None))
        check("2g. Historial previo intacto (evento 'iniciada' sigue ahí)",
              any(e.accion == "iniciada" and e.comentario == "evento previo" for e in evs),
              str([e.accion for e in evs]))
        check("2h. Bitácora OT B: 1 cierre_automatico",
              len([e for e in evs_b if e.accion == "cierre_automatico"]) == 1,
              str([e.accion for e in evs_b]))

    cat5 = client.get("/ordenes/estados/").json()
    check("2i. Catálogo tras migración: 5 estados (API)",
          len(cat5) == 5 and not any(e["nombre_estado"] == "En Monitoreo" for e in cat5),
          str([e["nombre_estado"] for e in cat5]))

    with Session(engine) as s:
        eq_mon = s.exec(select(EstadoEquipo).where(
            EstadoEquipo.nombre_estado == "En Monitoreo")).first()
        check("2j. Estado de EQUIPO 'En Monitoreo' (concepto IoT distinto) sigue vigente",
              eq_mon is not None, "estadoequipo sin 'En Monitoreo'")

    r = client.post(f"/ordenes/{ot_a_id}/monitorear", json={})
    check("2k. POST /ordenes/{id}/monitorear sigue eliminado (404)",
          r.status_code == 404, str(r.status_code))

    # ════════════════════════════════════════════════════════════
    # 3. IDEMPOTENCIA: 2ª corrida (arranque del backend) y 3ª (a mano)
    # ════════════════════════════════════════════════════════════
    print("-" * 66)
    create_db_and_tables()          # simula REINICIAR uvicorn
    print("(2ª corrida: create_db_and_tables — sin mensajes ✅ esperado)")
    _migrate_eliminar_en_monitoreo()  # corrida manual extra
    print("(3ª corrida: función directa — sin mensajes ✅ esperado)")
    print("-" * 66)

    with Session(engine) as s:
        evs_a = s.exec(select(BitacoraOT).where(
            BitacoraOT.orden_trabajo_id == ot_a_id)).all()
        cierres = [e for e in evs_a if e.accion == "cierre_automatico"]
        a = s.get(OrdenTrabajo, ot_a_id)
        n_est = len(s.exec(select(EstadoOT)).all())
        check("3a. Idempotente: sigue habiendo exactamente 1 cierre_automatico "
              "(NO duplica)", len(cierres) == 1, str(len(cierres)))
        check("3b. Idempotente: catálogo sigue en 5 estados", n_est == 5, str(n_est))
        est_map2 = {e.nombre_estado: e.id for e in s.exec(select(EstadoOT)).all()}
        check("3c. Las OTs siguen 'Completada'",
              a.estado_id == est_map2["Completada"], str(a.estado_id))

# ═════════════════════════════════════════════════════════════════
total = len(verificaciones)
ok = sum(verificaciones)
print("\n" + "=" * 60)
print(f"RESULTADO: {ok}/{total} verificaciones OK")
if ok == total:
    print("OK ✓ — migración v2.1.6 idempotente (3 corridas sin duplicados)")
else:
    print("HAY FALLOS ✗ — revisar líneas [FALLO] arriba")
# Limpieza de la carpeta temporal
import shutil
shutil.rmtree(TMP_DIR, ignore_errors=True)
sys.exit(0 if ok == total else 1)
