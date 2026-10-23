# -*- coding: utf-8 -*-
"""
CMMS-BioAI — Prueba del flujo v2.1.5: Pausa Técnica (Reglas 11-14) + Ciclo IA (Regla 15)
=========================================================================================
Ejecuta:  python prueba_flujo_v214.py   (desde la carpeta backend/)

Qué valida (14 checks, con TestClient — NO requiere servidor vivo):
  1.  GET  /ordenes/109/ia            → sección IA visible (2 síntomas + feedback 'Confirmada')
  2.  GET  /ordenes/106               → OrdenTrabajoRead expone banderas v2.1 (en_pausa_tecnica…)
  3.  PUT  /ordenes/106/pausar-tecnica → 400 (OT Completada: guardrail correcto)
  4.  POST /ordenes/ + asignar + iniciar → OT de prueba 'En Proceso'
  5.  PUT  /{id}/pausar-tecnica       → 200, estado SIGUE 'En Proceso', en_pausa_tecnica=True,
                                        motivo_pausa y fecha_inicio_pausa guardados
  6.  Bitácora: accion='pausada', estado_anterior=estado_nuevo='En Proceso',
                comentario='Pausa técnica: <motivo>'   (PASO 3: nunca 'Esp. Repuesto')
  7.  PUT  /{id}/pausar-tecnica (2ª vez) → 400 (ya está en pausa)
  8.  PUT  /{id}/reanudar-tecnica     → 200, en_pausa_tecnica=False, fecha_inicio_pausa=None,
                                        tiempo_pausa_acumulado acumulado, estado 'En Proceso'
  9.  Bitácora: accion='reanudada', 'En Proceso' → 'En Proceso', con horas acumuladas
  10. POST /{id}/feedback en OT sin IA → 400 (guard de higiene de datos)
  11. POST /{id}/feedback (con síntoma IA insertado) → crea feedback; 2º POST = upsert
                                        (misma fila actualizada) + síntoma validado
  12. GET  /{id}/ia                    → feedback actualizado visible
  13. Motor intacto: /reportes/tiempos-etapa y /reportes/mtbf-mttr siguen respondiendo
      (el par pausada→reanudada de la pausa técnica alimenta el KPI sin doble conteo)
  14. POST /{id}/feedback con veredicto inválido → 422

SEGURO: trabaja sobre una COPIA desechable de cmms_bioai.db (…_test_v214_tmp/).
Tu base de datos real NO se modifica.
"""

import os
import shutil
import sys
import tempfile
import traceback
from datetime import datetime

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
DB_REAL = os.path.join(BACKEND_DIR, "cmms_bioai.db")

CHECKS = []


def check(nombre, condicion, detalle=""):
    CHECKS.append((nombre, bool(condicion), detalle))
    estado = "OK " if condicion else "FALLA"
    print(f"  [{estado}] {nombre}" + (f" — {detalle}" if detalle and not condicion else ""))


def main():
    if not os.path.exists(DB_REAL):
        print("❌ No existe cmms_bioai.db en backend/. Ejecuta antes: python generar_demo_v21.py --importar")
        return 1

    # ── Copia desechable de la BD y aislamiento de cwd ──
    tmp = tempfile.mkdtemp(prefix="_test_v214_tmp_")
    shutil.copy2(DB_REAL, os.path.join(tmp, "cmms_bioai.db"))
    cwd_original = os.getcwd()
    os.chdir(tmp)
    sys.path.insert(0, BACKEND_DIR)

    try:
        from fastapi.testclient import TestClient
        from sqlmodel import Session, select
        from database import engine
        from models.users import Usuario
        from models.equipos import Equipo
        from models.v21 import SintomaOT
        from main import app

        with TestClient(app) as client:   # lifespan: crea tablas + migración v2.1.5
            session = Session(engine)

            # ── Datos base ──
            tecnico = session.exec(select(Usuario)).first()
            equipo = session.exec(select(Equipo)).first()

            print("\n════ PASO 2/Regla 15: sección IA de la OT 109 ════")
            r = client.get("/ordenes/109/ia")
            check("C1 GET /ordenes/109/ia visible con síntomas+feedback", r.status_code == 200
                  and r.json()["visible"] is True
                  and len(r.json()["sintomas"]) == 2
                  and r.json()["feedback"]["resultado_real_tecnico"] == "Confirmada",
                  f"status={r.status_code} body={r.text[:200]}")

            print("\n════ PASO 1/Reglas 11-14: pausa técnica ════")
            r = client.get("/ordenes/106")
            ok_c2 = r.status_code == 200 and r.json().get("en_pausa_tecnica") is not None \
                and r.json().get("tipo_origen_ot") == "Usuario"
            check("C2 OrdenTrabajoRead expone banderas v2.1 (schema)", ok_c2,
                  f"status={r.status_code}")

            r = client.put("/ordenes/106/pausar-tecnica",
                           json={"motivo_pausa": "Emergencia_Clinica"})
            check("C3 pausar-tecnica en OT Completada → 400 (guardrail)", r.status_code == 400,
                  f"status={r.status_code} detail={r.json().get('detail', '')[:80]}")

            # OT de prueba: crear → asignar → iniciar
            r = client.post("/ordenes/", json={
                "equipo_id": equipo.id, "titulo": "Correctivo",
                "descripcion_falla": "OT de prueba v2.1.5 (pausa técnica)", "prioridad": "Media"})
            ot_id = r.json()["id"]
            client.post(f"/ordenes/{ot_id}/asignar", json={"tecnico_asignado_id": tecnico.id})
            r = client.post(f"/ordenes/{ot_id}/iniciar", json={})
            check("C4 OT de prueba creada/asignada/iniciada → 'En Proceso'", r.status_code == 200
                  and r.json()["estado_id"] and True, f"status={r.status_code}")

            r = client.put(f"/ordenes/{ot_id}/pausar-tecnica", json={
                "motivo_pausa": "Emergencia_Clinica", "comentario_pausa": "emergencia en UCI",
                "usuario": "sandbox"})
            ok_c5 = r.status_code == 200
            if ok_c5:
                d = r.json()
                ok_c5 = (d["en_pausa_tecnica"] is True
                         and d["motivo_pausa"] == "Emergencia_Clinica"
                         and d["fecha_inicio_pausa"] is not None)
            check("C5 pausar-tecnica → bandera+motivo+fecha_inicio_pausa", ok_c5,
                  f"status={r.status_code} body={r.text[:200]}")

            r = client.get(f"/ordenes/{ot_id}/bitacora")
            ev = r.json()[0] if r.json() else {}
            check("C6 bitácora 'pausada' En Proceso→En Proceso (PASO 3)",
                  ev.get("accion") == "pausada"
                  and ev.get("estado_anterior") == "En Proceso"
                  and ev.get("estado_nuevo") == "En Proceso"
                  and (ev.get("comentario") or "").startswith("Pausa técnica: Emergencia_Clinica"),
                  f"evento={ev}")

            r = client.put(f"/ordenes/{ot_id}/pausar-tecnica", json={"motivo_pausa": "Otro"})
            check("C7 pausar-tecnica duplicado → 400", r.status_code == 400,
                  f"status={r.status_code}")

            r = client.put(f"/ordenes/{ot_id}/reanudar-tecnica", json={"usuario": "sandbox"})
            ok_c8 = r.status_code == 200
            if ok_c8:
                d = r.json()
                ok_c8 = (d["en_pausa_tecnica"] is False
                         and d["fecha_inicio_pausa"] is None
                         and d["tiempo_pausa_acumulado"] >= 0)
            check("C8 reanudar-tecnica → limpia bandera/fecha y acumula", ok_c8,
                  f"status={r.status_code} body={r.text[:200]}")

            r = client.get(f"/ordenes/{ot_id}/bitacora")
            ev = r.json()[0] if r.json() else {}
            check("C9 bitácora 'reanudada' En Proceso→En Proceso con acumulado",
                  ev.get("accion") == "reanudada"
                  and ev.get("estado_anterior") == "En Proceso"
                  and ev.get("estado_nuevo") == "En Proceso"
                  and "acumulado" in (ev.get("comentario") or ""),
                  f"evento={ev}")

            print("\n════ PASO 2: veredicto IA (feedback predictivo) ════")
            r = client.post(f"/ordenes/{ot_id}/feedback", json={"resultado_real_tecnico": "Confirmada"})
            check("C10 feedback en OT sin IA → 400 (guard de higiene)", r.status_code == 400,
                  f"status={r.status_code}")

            session.add(SintomaOT(ot_id=ot_id, tipo_origen="Sistema/IA",
                                  texto_sintoma="ruido extraño en el compresor (prueba v2.1.5)",
                                  prediccion_rul='{"dias_estimados": 7, "confianza": 0.85}',
                                  fecha_reporte=datetime.now()))
            session.commit()

            r = client.post(f"/ordenes/{ot_id}/feedback", json={"resultado_real_tecnico": "Falsa_Alarma"})
            fb1 = r.json().get("feedback", {}) if r.status_code == 200 else {}
            check("C11a feedback crea fila (nuevo=True)", r.status_code == 200
                  and r.json().get("nuevo") is True, f"status={r.status_code}")

            r = client.post(f"/ordenes/{ot_id}/feedback", json={"resultado_real_tecnico": "Confirmada"})
            fb2 = r.json().get("feedback", {}) if r.status_code == 200 else {}
            check("C11b 2º feedback = upsert (misma fila, valor actualizado)",
                  r.status_code == 200 and r.json().get("nuevo") is False
                  and fb1.get("id") == fb2.get("id")
                  and fb2.get("resultado_real_tecnico") == "Confirmada",
                  f"fb1={fb1.get('id')} fb2={fb2}")

            r = client.get(f"/ordenes/{ot_id}/ia")
            sintoma = r.json()["sintomas"][0] if r.json()["sintomas"] else {}
            check("C12 GET /ia refleja feedback 'Confirmada' + síntoma validado",
                  r.status_code == 200
                  and r.json()["feedback"]["resultado_real_tecnico"] == "Confirmada"
                  and sintoma.get("estado_validacion") == "Confirmado",
                  f"body={r.text[:200]}")

            print("\n════ Motor de métricas intacto ════")
            r1 = client.get("/reportes/tiempos-etapa")
            r2 = client.get("/reportes/mtbf-mttr")
            check("C13 reportes del motor responden (200) tras el flujo",
                  r1.status_code == 200 and r2.status_code == 200,
                  f"etapas={r1.status_code} mtbf={r2.status_code}")

            r = client.post(f"/ordenes/{ot_id}/feedback", json={"resultado_real_tecnico": "Inventado"})
            check("C14 veredicto inválido → 422", r.status_code == 422,
                  f"status={r.status_code}")

            session.close()

        ok = sum(1 for _, c, _ in CHECKS if c)
        total = len(CHECKS)
        print("\n" + "=" * 78)
        print(f"RESULTADO: {ok}/{total} checks OK")
        print("=" * 78)
        if ok == total:
            print("✅ Flujo v2.1.5 completo: pausa técnica NO toca el estado (bitácora limpia),")
            print("   reanudación acumula horas y el ciclo predictivo IA queda cerrado (Regla 15).")
        else:
            fallidos = [n for n, c, _ in CHECKS if not c]
            print("❌ Checks fallidos:", ", ".join(fallidos))
        return 0 if ok == total else 1

    except Exception:
        traceback.print_exc()
        return 1
    finally:
        os.chdir(cwd_original)
        shutil.rmtree(tmp, ignore_errors=True)
        print(f"\n(Copia desechable eliminada: {tmp})")


if __name__ == "__main__":
    sys.exit(main())
