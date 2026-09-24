"""
Baixa do neuPrint os pesos sinapticos agregados do circuito Giant Fiber (gera
gf_circuit_neuprint.json). Roda no host, com o venv do projeto:

  pip install neuprint-python
  export NEUPRINT_APPLICATION_CREDENTIALS=<seu token em neuprint.janelia.org>
  python3 pull_neuprint_weights.py

O que este script busca:
- hemibrain:v1.2.1 -> sinapses LC4->GF e LPLC2->GF (deve bater ~perto dos
  numeros do paper Ache et al. 2019: 2442 e 1366, mas o hemibrain e uma
  reconstrucao diferente da usada no paper, entao os numeros podem variar
  um pouco -- isso e esperado e vale documentar a diferenca)
- Tenta tambem localizar GF, PSI, TTMn no hemibrain (nem sempre o corpo
  celular completo do GF esta no volume do hemibrain, que cobre so o
  cerebro central -- se nao achar, o script avisa e voce fica so com os
  pesos LC4/LPLC2->GF, que ja e uma melhoria real sobre o dado da literatura)
"""

import json
import os
import sys

from neuprint import Client, fetch_neurons, fetch_adjacencies, NeuronCriteria as NC

TOKEN = os.environ.get("NEUPRINT_APPLICATION_CREDENTIALS", "")   # nunca escrever o token aqui
DATASET = "hemibrain:v1.2.1"

if not TOKEN:
    sys.exit("Defina o token do neuPrint: export NEUPRINT_APPLICATION_CREDENTIALS=...")
client = Client("https://neuprint.janelia.org", dataset=DATASET, token=TOKEN)

resultado = {
    "source": f"neuPrint {DATASET}, consulta ao vivo (rode este script para reproduzir)",
    "nodes": [],
    "edges": [],
}

pares_para_buscar = [
    ("LC4", "giant fiber"),
    ("LPLC2", "giant fiber"),
]

# Busca os tipos de neuronio de interesse
for tipo in ["LC4", "LPLC2"]:
    neurons_df, _ = fetch_neurons(NC(type=tipo))
    print(f"{tipo}: {len(neurons_df)} neuronios encontrados no hemibrain")

# Tenta localizar o Giant Fiber por nome/tipo (pode variar: 'Giant Fiber', 'GF')
for nome_candidato in ["Giant Fiber", "GF"]:
    df, _ = fetch_neurons(NC(type=nome_candidato))
    if len(df):
        print(f"Giant Fiber encontrado como tipo '{nome_candidato}': {len(df)} neuronios")
        gf_bodyids = df["bodyId"].tolist()
        break
else:
    gf_bodyids = None
    print("AVISO: nao achei o Giant Fiber por tipo no hemibrain. "
          "Pode ser preciso buscar por instance/nome exato no neuPrint Explorer "
          "(https://neuprint.janelia.org) e colar os bodyIds aqui manualmente.")

if gf_bodyids:
    for tipo in ["LC4", "LPLC2"]:
        # fetch_adjacencies retorna (neuron_df, connection_df) NESSA ordem --
        # o dataframe de conexoes e o SEGUNDO valor, nao o primeiro.
        _, conn_df = fetch_adjacencies(NC(type=tipo), NC(bodyId=gf_bodyids))
        if len(conn_df) and "weight" not in conn_df.columns:
            print(f"AVISO: colunas inesperadas em conn_df: {list(conn_df.columns)}")
        peso_total = int(conn_df["weight"].sum()) if len(conn_df) and "weight" in conn_df.columns else 0
        n_neuronios = conn_df["bodyId_pre"].nunique() if len(conn_df) and "bodyId_pre" in conn_df.columns else 0
        print(f"{tipo} -> GF: {n_neuronios} neuronios pre-sinapticos, {peso_total} sinapses totais")
        resultado["edges"].append({
            "source": tipo, "target": "GF", "weight": peso_total,
            "n_presyn_neurons": n_neuronios, "type": "chemical",
            "data_quality": "neuprint_live_query", "dataset": DATASET,
        })

with open("gf_circuit_neuprint.json", "w") as f:
    json.dump(resultado, f, indent=2)

print("\nSalvo em gf_circuit_neuprint.json -- manda esse arquivo de volta.")
