import streamlit as st
import pandas as pd
from datetime import date
from sqlalchemy import create_engine, text

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(page_title="Aqua Real - Móvil", page_icon="💧", layout="centered")

# --- CONEXIÓN A LA BASE DE DATOS EN LA NUBE ---
# Pega aquí tu URL de Supabase o Neon (PostgreSQL) si lo pruebas en local
DB_URL = st.secrets.get("DB_URL", "postgresql://usuario:password@host:5432/postgres")

@st.cache_resource
def get_engine():
    return create_engine(DB_URL)

engine = get_engine()

# --- SEGURIDAD BÁSICA (PIN) ---
PIN_CORRECTO = "1234"  # Cambia este PIN por el que prefieras

if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("💧 AQUA REAL")
    st.subheader("Acceso al Sistema")
    pin = st.text_input("Ingresa el PIN de seguridad:", type="password")
    if st.button("Entrar", use_container_width=True):
        if pin == PIN_CORRECTO:
            st.session_state.autenticado = True
            st.rerun()
        else:
            st.error("PIN incorrecto")
    st.stop()

# --- ENCABEZADO ---
st.markdown("<h2 style='text-align: center; color: #0277bd;'>💧 AQUA REAL - Control Móvil</h2>", unsafe_allow_html=True)

tab1, tab2, tab3 = st.tabs(["📝 Nuevo Surtido", "📋 Cobros y Notas", "🏢 Nuevo Cliente"])

# ==========================================
# PESTAÑA 1: REGISTRAR SURTIDO A CRÉDITO
# ==========================================
with tab1:
    try:
        with engine.connect() as conn:
            df_clientes = pd.read_sql("SELECT id_cliente, nombre_empresa FROM Clientes ORDER BY id_cliente", conn)
        
        if df_clientes.empty:
            st.warning("No hay clientes registrados. Agrega uno en la pestaña 'Nuevo Cliente'.")
        else:
            opciones_clientes = {f"{row['id_cliente']} - {row['nombre_empresa']}": row['id_cliente'] for _, row in df_clientes.iterrows()}
            
            with st.form("form_nuevo_surtido", clear_on_submit=True):
                cliente_sel = st.selectbox("Cliente:", list(opciones_clientes.keys()))
                
                col1, col2 = st.columns(2)
                with col1:
                    precio = st.number_input("Precio Unitario ($):", min_value=0.0, value=30.00, step=1.0)
                    entregados = st.number_input("Llenos Entregados:", min_value=0, value=0, step=1)
                with col2:
                    recibidos = st.number_input("Vacíos Recibidos:", min_value=0, value=0, step=1)
                    total_calc = entregados * precio
                    st.metric("Total a Crédito ($)", f"${total_calc:,.2f}")
                
                submitted = st.form_submit_button("✅ Registrar Surtido a Crédito", type="primary", use_container_width=True)
                
                if submitted:
                    if entregados == 0 and recibidos == 0:
                        st.error("Por favor llena las cantidades de garrafones.")
                    else:
                        id_cli = opciones_clientes[cliente_sel]
                        hoy = date.today().strftime("%Y-%m-%d")
                        total = entregados * precio
                        
                        query = text("""
                            INSERT INTO Surtidos (id_cliente, fecha_surtido, garrafones_entregados, garrafones_vacios_recibidos, precio_unitario, total_venta, estatus_pago)
                            VALUES (:cid, :fec, :ent, :rec, :pre, :tot, 'Pendiente')
                        """)
                        with engine.begin() as conn:
                            conn.execute(query, {
                                "cid": id_cli, "fec": hoy, "ent": entregados,
                                "rec": recibidos, "pre": precio, "tot": total
                            })
                        
                        diff = entregados - recibidos
                        st.success(f"Surtido registrado para {cliente_sel} por ${total:,.2f}")
                        if diff > 0:
                            st.warning(f"⚠️ ATENCIÓN: Quedaron a deber {diff} envase(s) vacío(s).")
                            
    except Exception as e:
        st.error(f"Error de conexión: {e}")

# ==========================================
# PESTAÑA 2: VER REGISTROS Y MARCAR PAGADA
# ==========================================
with tab2:
    if st.button("🔄 Actualizar Lista", use_container_width=True):
        st.rerun()
        
    try:
        query_historial = """
            SELECT s.id_surtido AS "ID", c.nombre_empresa AS "Cliente", s.fecha_surtido AS "Fecha", 
                   s.garrafones_entregados AS "Entregados", s.garrafones_vacios_recibidos AS "Vacíos", 
                   s.total_venta AS "Total", s.estatus_pago AS "Estatus", s.id_cliente
            FROM Surtidos s
            JOIN Clientes c ON s.id_cliente = c.id_cliente
            ORDER BY s.id_surtido DESC LIMIT 30
        """
        with engine.connect() as conn:
            df_surtidos = pd.read_sql(query_historial, conn)
            
        if df_surtidos.empty:
            st.info("No hay surtidos registrados aún.")
        else:
            st.dataframe(df_surtidos.drop(columns=["id_cliente"]), use_container_width=True, hide_index=True)
            
            pendientes = df_surtidos[df_surtidos["Estatus"] == "Pendiente"]
            if not pendientes.empty:
                st.divider()
                st.subheader("✔ Marcar Nota como PAGADA")
                opciones_pago = {
                    f"Nota #{row['ID']} | {row['Cliente']} (${row['Total']:,.2f})": (row['ID'], row['id_cliente'], row['Total'])
                    for _, row in pendientes.iterrows()
                }
                nota_sel = st.selectbox("Selecciona nota a liquidar:", list(opciones_pago.keys()))
                
                if st.button("Confirmar Pago", type="primary", use_container_width=True):
                    id_s, id_c, monto = opciones_pago[nota_sel]
                    fecha_hoy = date.today().strftime("%Y-%m-%d")
                    
                    with engine.begin() as conn:
                        conn.execute(text("UPDATE Surtidos SET estatus_pago = 'Pagado' WHERE id_surtido = :id"), {"id": id_s})
                        conn.execute(text("""
                            INSERT INTO Pagos (id_cliente, fecha_pago, monto_pagado, metodo_pago, referencia)
                            VALUES (:cid, :fec, :monto, 'Transferencia/Efectivo', :ref)
                        """), {"cid": id_c, "fec": fecha_hoy, "monto": monto, "ref": f"Nota #{id_s}"})
                        
                    st.success(f"Pago de Nota #{id_s} registrado correctamente.")
                    st.rerun()
                    
    except Exception as e:
        st.error(f"Error al cargar datos: {e}")

# ==========================================
# PESTAÑA 3: REGISTRAR CLIENTE NUEVO
# ==========================================
with tab3:
    with st.form("form_cliente", clear_on_submit=True):
        nom = st.text_input("Empresa:")
        cont = st.text_input("Contacto:")
        tel = st.text_input("Teléfono:")
        
        if st.form_submit_button("Guardar Cliente", type="primary", use_container_width=True):
            if not nom.strip():
                st.warning("Escribe el nombre de la empresa.")
            else:
                with engine.begin() as conn:
                    conn.execute(text("""
                        INSERT INTO Clientes (nombre_empresa, contacto, telefono)
                        VALUES (:nom, :cont, :tel)
                    """), {"nom": nom.strip(), "cont": cont.strip(), "tel": tel.strip()})
                st.success(f"Cliente {nom} guardado.")
