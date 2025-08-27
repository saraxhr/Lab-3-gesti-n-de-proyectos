import pandas as pd
from datetime import datetime, timedelta
import plotly.express as px
from dash import Dash, dcc, html, dash_table, Input, Output

# =========================
# Definición del proyecto
# =========================
acts = {
 "A":{"name":"Análisis de Requisitos","dur":3,"pred":[]},
 "B":{"name":"Diseño Mecánico Gripper","dur":6,"pred":["A"]},
 "C":{"name":"Fabricación Gripper (CNC)","dur":10,"pred":["B"]},
 "D":{"name":"Diseño Circuito Sensores","dur":5,"pred":["A"]},
 "E":{"name":"Adquisición Componentes","dur":20,"pred":["D"]},
 "F":{"name":"Ensamblaje Placa Sensores","dur":5,"pred":["E","G"]},
 "G":{"name":"Modificación Firmware","dur":18,"pred":["A"]},
 "H":{"name":"Montaje Mecánico Gripper","dur":3,"pred":["C","E"]},
 "I":{"name":"Integración Eléctrica","dur":3,"pred":["F","H"]},
 "J":{"name":"Integración Inicial (SW/HW)","dur":5,"pred":["G","I"]},
 "K":{"name":"Pruebas de Estrés y Calidad","dur":10,"pred":["J"]},
 "L":{"name":"Desarrollo GUI de Control","dur":15,"pred":["A"]},
 "M":{"name":"Integración Final (con GUI)","dur":4,"pred":["K","L"]},
 "N":{"name":"Documentación Técnica","dur":5,"pred":["P"]},
 "O":{"name":"Calibración Fina y Ajustes","dur":3,"pred":["K"]},
 "P":{"name":"Pruebas de Aceptación (UAT)","dur":5,"pred":["M","O"]},
 "Q":{"name":"Creación Material Marketing","dur":10,"pred":["M"]},
 "R":{"name":"Empaque y Logística","dur":2,"pred":["N","Q"]},
}

# =========================
# Cálculo CPM (ES/EF/LS/LF)
# =========================
ES, EF, topo = {}, {}, []
pending = set(acts.keys())
while pending:
    progressed = False
    for a in list(pending):
        if all(p in EF for p in acts[a]["pred"]):
            ES[a] = max([EF[p] for p in acts[a]["pred"]], default=0)
            EF[a] = ES[a] + acts[a]["dur"]
            topo.append(a)
            pending.remove(a)
            progressed = True
    if not progressed:
        raise RuntimeError("Ciclo en la red; revise precedencias.")

succ = {k: [] for k in acts}
for k, v in acts.items():
    for p in v["pred"]:
        succ[p].append(k)

project_duration = max(EF.values())

LF, LS = {}, {}
terminal = [k for k in acts if len(succ[k]) == 0]
for t in terminal:
    LF[t] = project_duration
    LS[t] = LF[t] - acts[t]["dur"]

remaining = set(acts.keys()) - set(terminal)
while remaining:
    progressed = False
    for a in list(remaining):
        if all(s in LS for s in succ[a]):
            LF[a] = min([LS[s] for s in succ[a]]) if succ[a] else project_duration
            LS[a] = LF[a] - acts[a]["dur"]
            remaining.remove(a)
            progressed = True
    if not progressed:
        raise RuntimeError("No se pudo completar el pase hacia atrás.")

slack = {k: LS[k] - ES[k] for k in acts}

# Enumeración de rutas y rutas críticas
def enumerate_paths(start_nodes, end_nodes):
    def dfs(node, path, dur):
        if node == "START":
            for s in start_nodes:
                yield from dfs(s, path+[s], dur+acts[s]["dur"])
        else:
            if node in end_nodes:
                yield path, dur
            for s in succ[node]:
                yield from dfs(s, path+[s], dur+acts[s]["dur"])
    return list(dfs("START", [], 0))

starts = [k for k, v in acts.items() if not v["pred"]]
ends   = [k for k in acts if not succ[k]]
all_paths = enumerate_paths(starts, ends)
critical_paths = [p for p in all_paths if p[1] == project_duration]

# DataFrame CPM base
df_cpm = pd.DataFrame([{
    "ID": a,
    "Actividad": acts[a]["name"],
    "Duración (días)": acts[a]["dur"],
    "Predecesoras": ", ".join(acts[a]["pred"]) if acts[a]["pred"] else "–",
    "ES": ES[a], "EF": EF[a], "LS": LS[a], "LF": LF[a],
    "Holgura": slack[a],
    "Crítica": "Sí" if slack[a] == 0 else "No"
} for a in topo])

# DataFrame rutas críticas
df_paths = pd.DataFrame({
    "Ruta #": list(range(1, len(critical_paths)+1)),
    "Secuencia": ["–".join(p[0]) for p in critical_paths],
    "Duración (días)": [p[1] for p in critical_paths]
})

# Base temporal para Gantt
base = datetime(2025, 1, 1)
def build_gantt(df_subset: pd.DataFrame):
    # df_subset es la tabla CPM filtrada/ordenada por el usuario
    # Reconstruimos Start/Finish a partir de ES/EF
    gdf = pd.DataFrame([{
        "ID": row["ID"],
        "Actividad": row["Actividad"],
        "Start": base + timedelta(days=int(row["ES"])),
        "Finish": base + timedelta(days=int(row["EF"])),
        "Crítica": (row["Crítica"] == "Sí")
    } for _, row in df_subset.iterrows()])
    # Si el subset está vacío, evitamos error
    if gdf.empty:
        gdf = pd.DataFrame(columns=["ID","Actividad","Start","Finish","Crítica"])
    fig = px.timeline(
        gdf,
        x_start="Start", x_end="Finish", y="ID",
        color="Crítica",
        hover_data={"Actividad": True, "Start": True, "Finish": True},
        title=f"Gantt interactivo – Duración total (proyecto): {project_duration} días"
    )
    fig.update_yaxes(autorange="reversed")
    return fig

# =========================
# App Dash
# =========================
app = Dash(__name__)
app.title = "CPM + Gantt UVG-Bot 1.2"

app.layout = html.Div(
    style={"fontFamily":"Inter, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial", "padding":"24px"},
    children=[
        html.H2("UVG-Bot 1.2 Gripper – CPM interactivo + Gantt", style={"marginBottom":"8px"}),
        html.Div(f"Duración total del proyecto: {project_duration} días", style={"marginBottom":"16px"}),
        html.Div([
            html.Div([
                html.H4("Rutas críticas detectadas", style={"marginBottom":"8px"}),
                dash_table.DataTable(
                    id="tbl-paths",
                    data=df_paths.to_dict("records"),
                    columns=[{"name":c, "id":c} for c in df_paths.columns],
                    style_table={"overflowX":"auto"},
                    page_size=5
                )
            ], style={"flex":"1", "marginRight":"16px"}),

            html.Div([
                html.H4("Tabla CPM (ordenable / filtrable)", style={"marginBottom":"8px"}),
                dash_table.DataTable(
                    id="tbl-cpm",
                    data=df_cpm.to_dict("records"),
                    columns=[{"name":c, "id":c, "type":"text"} if c in ["ID","Actividad","Predecesoras","Crítica"]
                             else {"name":c, "id":c, "type":"numeric"}
                             for c in df_cpm.columns],
                    sort_action="native",
                    filter_action="native",  # <-- filtros por columna
                    page_size=15,
                    style_table={"overflowX":"auto"},
                    style_cell={"textAlign":"center", "minWidth":"90px", "width":"120px", "maxWidth":"200px"},
                    style_data_conditional=[
                        {
                            "if": {"filter_query": "{Crítica} = 'Sí'"},
                            "backgroundColor": "rgba(255,0,0,0.10)"
                        }
                    ],
                    # Estas props permiten tomar los datos filtrados/ordenados en el callback:
                    derived_virtual_data=df_cpm.to_dict("records"),
                    derived_virtual_selected_rows=[]
                ),
                html.Div("Tip: usa el filtro de la columna 'Crítica' = Sí para ver sólo las actividades críticas.", 
                         style={"marginTop":"8px", "fontSize":"14px", "color":"#555"})
            ], style={"flex":"2"})
        ], style={"display":"flex", "flexWrap":"wrap", "marginBottom":"24px"}),

        html.H4("Gantt interactivo (se actualiza según filtros/orden de la tabla)"),
        dcc.Graph(id="gantt-graph", figure=build_gantt(df_cpm))
    ]
)

# Callback: refrescar Gantt según la tabla filtrada/ordenada
@app.callback(
    Output("gantt-graph", "figure"),
    Input("tbl-cpm", "derived_virtual_data")
)
def update_gantt(derived_virtual_data):
    # derived_virtual_data refleja los datos de la tabla tal como los ve el usuario (tras filtros/orden)
    df_view = pd.DataFrame(derived_virtual_data) if derived_virtual_data else df_cpm.copy()
    return build_gantt(df_view)

if __name__ == "__main__":
    app.run(debug=True)
