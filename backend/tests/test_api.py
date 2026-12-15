"""Pruebas sin red: usan los seeds reales y una carpeta runtime temporal."""
import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import SEED_DIR
from main import app
from storage import JsonStore, get_store

API = "/api/vigilancia"


@pytest.fixture()
def tmp_runtime(tmp_path):
    return tmp_path / "runtime"


@pytest.fixture()
def client(tmp_runtime):
    store = JsonStore(SEED_DIR, tmp_runtime)
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def evidencia(**extra):
    base = {
        "id": "ev-test", "hechoId": "HP2", "fechaCaptacion": "2025-04-10", "periodoReferencia": "SE 14-2025",
        "hallazgo": "Dato de prueba", "fuente": "DIRESA Callao", "nivelFuente": "OFICIAL",
        "origen": "PRIMARIA", "enlace": "", "mecanismo": "MANUAL", "direccion": "NEUTRA",
    }
    base.update(extra)
    return base


# ---------------- salud y lectura ----------------
def test_salud(client):
    r = client.get(f"{API}/salud")
    assert r.status_code == 200 and r.json()["estado"] == "ok"


def test_diseno_callao(client):
    r = client.get(f"{API}/Callao/diseno")
    assert r.status_code == 200
    d = r.json()
    assert [h["id"] for h in d["hechos"]] == ["HP1", "HP2", "HP3", "HP4"]
    assert set(d["escenarios"]) == {"e1_cal", "e2_cal"}


def test_territorio_sin_datos_da_404(client):
    assert client.get(f"{API}/Lima/diseno").status_code == 404
    assert client.get(f"{API}/Lima/captacion").status_code == 404
    assert client.get(f"{API}/..%2F..%2Fetc/captacion").status_code == 404


def test_captacion_no_envia_nulos(client):
    c = client.get(f"{API}/Callao/captacion").json()
    ev3 = next(e for e in c["evidencias"] if e["id"] == "ev-3")
    assert "valorIndicador" not in ev3           # el TS lo espera como undefined, no null
    assert len(c["perfiles"]) == 3 and len(c["senales"]) == 2


# ---------------- evidencias ----------------
def test_registrar_evidencia_persiste_y_no_toca_el_seed(client, tmp_runtime):
    antes = (SEED_DIR / "callao.captacion.json").read_text(encoding="utf-8")
    r = client.post(f"{API}/Callao/evidencias", json=evidencia())
    assert r.status_code == 201 and r.json()["id"] == "ev-test"
    assert len(client.get(f"{API}/Callao/captacion").json()["evidencias"]) == 4
    assert (tmp_runtime / "callao.captacion.json").is_file()
    assert (SEED_DIR / "callao.captacion.json").read_text(encoding="utf-8") == antes


def test_evidencia_sin_id_recibe_uno(client):
    r = client.post(f"{API}/Callao/evidencias", json=evidencia(id=""))
    assert r.status_code == 201 and r.json()["id"].startswith("ev-") and len(r.json()["id"]) > 3


def test_evidencia_duplicada_409(client):
    assert client.post(f"{API}/Callao/evidencias", json=evidencia()).status_code == 201
    assert client.post(f"{API}/Callao/evidencias", json=evidencia()).status_code == 409


def test_evidencia_hecho_inexistente_422(client):
    r = client.post(f"{API}/Callao/evidencias", json=evidencia(hechoId="HP99"))
    assert r.status_code == 422 and "HP99" in r.json()["detail"]


def test_evidencia_fecha_invalida_422_con_texto(client):
    r = client.post(f"{API}/Callao/evidencias", json=evidencia(fechaCaptacion="10/04/2025"))
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


def test_evidencia_nivel_invalido_422(client):
    assert client.post(f"{API}/Callao/evidencias", json=evidencia(nivelFuente="BLOG")).status_code == 422


# ---------------- perfiles ----------------
def perfil_hp4(**extra):
    base = {
        "hechoId": "HP4", "modalidad": "DIRIGIDA", "informacionRequerida": "Casos confirmados",
        "planIds": ["p4a"], "onpIds": [], "externosIds": ["x-nuevo"],
        "fuentes": [{"nombre": "CDC-MINSA", "nivel": "OFICIAL", "principal": True}],
        "acceso": "Portal", "terminos": ["casos"], "ecuacion": "casos Y Callao", "filtros": "Callao",
        "mecanismo": "MANUAL", "frecuencia": "Semanal", "pertinencia": "Solo Callao",
    }
    base.update(extra)
    return base


EXTERNO = {"id": "x-nuevo", "titulo": "Reporte", "fuente": "CDC-MINSA", "nivel": "OFICIAL",
           "fecha": "2025-04", "tipoFecha": "PUBLICACION", "fragmento": "...", "url": "https://example.org/r", "doi": None}


def test_guardar_perfil_incorpora_externos_al_material(client):
    r = client.put(f"{API}/Callao/perfiles/HP4", json={"perfil": perfil_hp4(), "externos": [EXTERNO]})
    assert r.status_code == 200 and r.json()["hechoId"] == "HP4"
    c = client.get(f"{API}/Callao/captacion").json()
    assert any(p["hechoId"] == "HP4" for p in c["perfiles"]) and len(c["perfiles"]) == 4
    hp4 = next(m for m in c["material"] if m["hechoId"] == "HP4")
    assert "x-nuevo" in [x["id"] for x in hp4["resultadosExternos"]]


def test_guardar_perfil_reemplaza_el_anterior(client):
    for _ in range(2):
        assert client.put(f"{API}/Callao/perfiles/HP4", json={"perfil": perfil_hp4(), "externos": [EXTERNO]}).status_code == 200
    c = client.get(f"{API}/Callao/captacion").json()
    assert sum(p["hechoId"] == "HP4" for p in c["perfiles"]) == 1
    hp4 = next(m for m in c["material"] if m["hechoId"] == "HP4")
    assert [x["id"] for x in hp4["resultadosExternos"]].count("x-nuevo") == 1


def test_perfil_con_ids_inexistentes_422_y_no_escribe(client, tmp_runtime):
    r = client.put(f"{API}/Callao/perfiles/HP4", json={"perfil": perfil_hp4(), "externos": []})
    assert r.status_code == 422 and "x-nuevo" in r.json()["detail"]
    assert not (tmp_runtime / "callao.captacion.json").exists()


def test_perfil_hecho_distinto_a_la_ruta_400(client):
    r = client.put(f"{API}/Callao/perfiles/HP3", json={"perfil": perfil_hp4(), "externos": [EXTERNO]})
    assert r.status_code == 400


# ---------------- señales ----------------
def senal(**extra):
    base = {"id": "sh-t", "fecha": "2025-04-10", "titulo": "Señal de prueba", "fuente": "Campo", "estado": "NUEVA"}
    base.update(extra)
    return base


EVAL = {"relevancia": "ALTA", "persistencia": "MEDIA", "impacto": "ALTA"}


def test_senal_flujo_completo(client):
    assert client.post(f"{API}/Callao/senales", json=senal()).status_code == 201
    r = client.put(f"{API}/Callao/senales/sh-t", json=senal(estado="PROPUESTA", evaluacion=EVAL))
    assert r.status_code == 200 and r.json()["estado"] == "PROPUESTA"
    guardada = next(s for s in client.get(f"{API}/Callao/captacion").json()["senales"] if s["id"] == "sh-t")
    assert guardada["evaluacion"]["impacto"] == "ALTA"


def test_senal_en_observacion_exige_evaluacion(client):
    assert client.post(f"{API}/Callao/senales", json=senal(estado="EN_OBSERVACION")).status_code == 422
    assert client.post(f"{API}/Callao/senales", json=senal(estado="PROPUESTA")).status_code == 422


def test_senal_inexistente_404_y_id_distinto_400(client):
    assert client.put(f"{API}/Callao/senales/no-existe", json=senal(id="no-existe")).status_code == 404
    assert client.put(f"{API}/Callao/senales/sh-1", json=senal(id="otra")).status_code == 400


# ---------------- búsqueda (solo validaciones, sin red) ----------------
@pytest.mark.parametrize("params,codigo", [
    ({"q": "ab"}, 422),
    ({"q": '"sin cerrar'}, 400),
    ({"q": "virus Y"}, 400),
    ({"q": "virus respiratorio", "niveles": ["XYZ"]}, 400),
    ({"q": "virus respiratorio", "desde": "2025-05-01", "hasta": "2025-01-01"}, 400),
])
def test_buscar_valida_antes_de_llamar_a_las_fuentes(client, params, codigo):
    assert client.get(f"{API}/buscar", params=params).status_code == codigo


def test_fuentes_agrupadas_por_nivel(client):
    g = client.get(f"{API}/fuentes").json()
    assert {"OFICIAL", "CIENTIFICA", "SENAL_TEMPRANA", "ABIERTA"} <= set(g)


# ---------------- almacén ----------------
def test_modificar_es_seguro_con_hilos(tmp_path):
    store = JsonStore(SEED_DIR, tmp_path / "rt")

    def agregar(i):
        def f(cap):
            cap["evidencias"].append({"id": f"t{i}"})
            return cap
        store.modificar("Callao", "captacion", f)

    hilos = [threading.Thread(target=agregar, args=(i,)) for i in range(25)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    ids = {e["id"] for e in store.leer("Callao", "captacion")["evidencias"]}
    assert {f"t{i}" for i in range(25)} <= ids and len(ids) == 28


def test_error_dentro_de_modificar_no_escribe(tmp_path):
    store = JsonStore(SEED_DIR, tmp_path / "rt")
    with pytest.raises(RuntimeError):
        store.modificar("Callao", "captacion", lambda cap: (_ for _ in ()).throw(RuntimeError("falla")))
    assert not (tmp_path / "rt").exists() or not list((tmp_path / "rt").glob("*.json"))
