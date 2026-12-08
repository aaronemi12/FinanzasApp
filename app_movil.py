import os
import json
import requests
from datetime import datetime
import streamlit as st

st.set_page_config(page_title="Mis Finanzas Móvil", page_icon="💳", layout="centered")

# --- PROTECCIÓN POR PIN ---
PIN_CORRECTO = str(st.secrets.get("APP_PIN", "1234"))

if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("🔒 Acceso Protegido")
    st.write("Ingresa tu PIN para ver tus saldos y registrar movimientos.")
    with st.form("form_login"):
        pin_ingresado = st.text_input("PIN de acceso", type="password", placeholder="••••")
        entrar = st.form_submit_button("Desbloquear", use_container_width=True, type="primary")
        if entrar:
            if pin_ingresado == PIN_CORRECTO:
                st.session_state.autenticado = True
                st.rerun()
            else:
                st.error("PIN incorrecto.")
    st.stop()

# --- CONEXIÓN A SUPABASE ---
if "SUPABASE_URL" in st.secrets:
    SUPABASE_URL = st.secrets["SUPABASE_URL"].rstrip("/") + "/rest/v1"
    SUPABASE_KEY = st.secrets["SUPABASE_KEY"]
else:
    cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_nube.json")
    with open(cfg_path, "r", encoding="utf-8-sig") as f:
        cfg = json.load(f)
    SUPABASE_URL = cfg["url"].rstrip("/") + "/rest/v1"
    SUPABASE_KEY = cfg["key"]

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation"
}

def db_get(tabla, params=""):
    r = requests.get(f"{SUPABASE_URL}/{tabla}" + (f"?{params}" if params else ""), headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r.json()

def db_post(tabla, data):
    r = requests.post(f"{SUPABASE_URL}/{tabla}", headers=HEADERS, json=data, timeout=15)
    r.raise_for_status()
    return r.json()

col_titulo, col_lock = st.columns([4, 1])
col_titulo.title("💳 Mis Finanzas Móvil")
if col_lock.button("🔒 Bloquear", use_container_width=True):
    st.session_state.autenticado = False
    st.rerun()

movs = db_get("movimientos", "select=*&order=fecha.desc,id.desc")
tarjetas = [t["nombre"] for t in db_get("tarjetas", "select=nombre&order=id.asc")] or ["TDC Principal"]
msis = db_get("msi", "select=meses_totales,meses_pagados,pago_mensual")

ing_ef = sum(float(m["monto"]) for m in movs if m["tipo"] == "Ingreso" and m["metodo"] == "Efectivo")
gas_ef = sum(float(m["monto"]) for m in movs if m["tipo"] in ("Gasto", "Pago Tarjeta") and m["metodo"] == "Efectivo")
ing_deb = sum(float(m["monto"]) for m in movs if m["tipo"] == "Ingreso" and m["metodo"] == "Debito")
gas_deb = sum(float(m["monto"]) for m in movs if m["tipo"] in ("Gasto", "Pago Tarjeta") and m["metodo"] == "Debito")
gas_tc = sum(float(m["monto"]) for m in movs if m["tipo"] == "Gasto" and m["metodo"] == "Credito")
pag_tc = sum(float(m["monto"]) for m in movs if m["tipo"] == "Pago Tarjeta")
deuda_msi = sum((int(x["meses_totales"]) - int(x["meses_pagados"])) * float(x["pago_mensual"])
                for x in msis if int(x["meses_pagados"]) < int(x["meses_totales"]))

c1, c2, c3 = st.columns(3)
c1.metric("Efectivo", f"${ing_ef - gas_ef:,.2f}")
c2.metric("Débito", f"${ing_deb - gas_deb:,.2f}")
c3.metric("Deuda TDC", f"${max(0.0, gas_tc - pag_tc) + deuda_msi:,.2f}")

st.divider()

tab1, tab2, tab3 = st.tabs(["➖ Registrar Gasto / Pago", "➕ Registrar Ingreso", "📋 Últimos Movimientos"])

with tab1:
    with st.form("form_gasto", clear_on_submit=True):
        fecha_g = st.date_input("Fecha", value=datetime.now())
        tipo_g = st.selectbox("Tipo", ["Gasto", "Pago Tarjeta"])
        metodo_g = st.selectbox("Método de Pago", ["Credito", "Debito", "Efectivo"])
        tarjeta_g = st.selectbox("Tarjeta (si aplica)", tarjetas)
        cat_g = st.selectbox("Categoría", ["Comida", "Transporte", "Servicios", "Salud", "Entretenimiento", "Suscripciones", "Renta", "Pago TDC", "Otros"])
        desc_g = st.text_input("Descripción", placeholder="Ej. Gasolina, Café, Súper...")
        monto_g = st.number_input("Monto ($)", min_value=0.0, step=10.0, format="%.2f")
        enviado_g = st.form_submit_button("Guardar Gasto / Pago", use_container_width=True, type="primary")

        if enviado_g:
            if monto_g <= 0:
                st.error("Ingresa un monto mayor a 0.")
            elif tipo_g == "Pago Tarjeta" and metodo_g == "Credito":
                st.warning("Para pagar tu tarjeta elige Débito o Efectivo como origen.")
            else:
                tar_final = tarjeta_g if (tipo_g == "Pago Tarjeta" or metodo_g == "Credito") else ""
                db_post("movimientos", {
                    "fecha": fecha_g.strftime("%Y-%m-%d"),
                    "tipo": tipo_g,
                    "categoria": cat_g,
                    "metodo": metodo_g,
                    "tarjeta": tar_final,
                    "descripcion": desc_g.strip() or cat_g,
                    "monto": monto_g
                })
                st.success("¡Guardado en la nube!")
                st.rerun()

with tab2:
    with st.form("form_ingreso", clear_on_submit=True):
        fecha_i = st.date_input("Fecha del ingreso", value=datetime.now())
        metodo_i = st.selectbox("Destino", ["Debito", "Efectivo"])
        cat_i = st.selectbox("Categoría", ["Sueldo", "Ventas", "Honorarios", "Reembolso", "Otros"])
        desc_i = st.text_input("Concepto", placeholder="Ej. Quincena, Venta...")
        monto_i = st.number_input("Monto ($)", min_value=0.0, step=50.0, format="%.2f")
        enviado_i = st.form_submit_button("Guardar Ingreso", use_container_width=True, type="primary")

        if enviado_i:
            if monto_i <= 0:
                st.error("Ingresa un monto mayor a 0.")
            else:
                db_post("movimientos", {
                    "fecha": fecha_i.strftime("%Y-%m-%d"),
                    "tipo": "Ingreso",
                    "categoria": cat_i,
                    "metodo": metodo_i,
                    "tarjeta": "",
                    "descripcion": desc_i.strip() or cat_i,
                    "monto": monto_i
                })
                st.success("¡Ingreso guardado en la nube!")
                st.rerun()

with tab3:
    for m in movs[:20]:
        signo = "+" if m["tipo"] == "Ingreso" else "-"
        color = "🟢" if m["tipo"] == "Ingreso" else "🔴"
        extra = f" ({m['tarjeta']})" if m.get("tarjeta") else ""
        st.write(f"{color} **{m['fecha']}** | {m['descripcion']} — **{signo}${float(m['monto']):,.2f}** _{m['metodo']}{extra}_")