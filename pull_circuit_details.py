"""
RODE NO FEDORA, com o venv moska ativo (igual ao pull_neuron_skeletons.py).

Baixa do neuPrint os dados para simular o circuito NEURONIO A NEURONIO:
  1. hemibrain: peso sinaptico de CADA LC4 e CADA LPLC2 ate o GF
  2. hemibrain: centroide dos sitios pos-sinapticos de cada um na lobula,
     ou seja, onde fica o dendrito -> define o campo receptivo (retinotopia)
  3. MANC (cordao nervoso): sinapses do GF (DNp01) para TTMn e PSI

  python pull_circuit_details.py      (troque TOKEN abaixo)
Gera circuit_population.json. Copie para a pasta do projeto (gf_rover/ e brain3d_kit/).
"""
import json
import sys

from neuprint import Client, NeuronCriteria as NC, SynapseCriteria as SC, set_default_client
from neuprint import fetch_adjacencies, fetch_neurons, fetch_synapses

TOKEN = "COLOQUE_SEU_TOKEN_AQUI"
SERVER = "https://neuprint.janelia.org"


def gf_body(client, names=("Giant Fiber", "GF")):
    for nm in names:
        df, _ = fetch_neurons(NC(type=nm), client=client)
        if len(df):
            return df["bodyId"].tolist()
    return []


def main():
    # guarda o cliente numa variavel: sem referencia ele e descartado e as consultas
    # falham com "No default Client has been set yet"
    hb = Client(SERVER, dataset="hemibrain:v1.2.1", token=TOKEN)
    set_default_client(hb)
    gf = gf_body(hb)
    print("GF (hemibrain):", gf)
    out = {"source": "neuPrint hemibrain:v1.2.1 (+ MANC)", "synthetic": False, "gf_ids": gf}
    for typ in ("LC4", "LPLC2"):
        neurons, _ = fetch_neurons(NC(type=typ), client=hb)
        ids = neurons["bodyId"].tolist()
        _, conn = fetch_adjacencies(NC(bodyId=ids), NC(bodyId=gf), client=hb)
        w = conn.groupby("bodyId_pre")["weight"].sum().to_dict() if len(conn) else {}
        syn = fetch_synapses(NC(bodyId=ids), SC(rois=["LO(R)"], type="post"), client=hb)
        cent = syn.groupby("bodyId")[["x", "y", "z"]].mean().round().astype(int) if len(syn) else None
        rows = []
        for bid in ids:
            d = cent.loc[bid].tolist() if cent is not None and bid in cent.index else None
            rows.append({"id": int(bid), "w_gf": int(w.get(bid, 0)), "dend_lo": d})
        out[typ] = rows
        print(f"{typ}: {len(rows)} neuronios, {sum(r['w_gf'] for r in rows)} sinapses no GF, "
              f"{sum(r['dend_lo'] is not None for r in rows)} com dendrito na lobula")

    out["manc"] = None
    for ds in ("manc:v1.2.1", "manc:v1.0"):
        try:
            mc = Client(SERVER, dataset=ds, token=TOKEN)
            gfm, _ = fetch_neurons(NC(type="DNp01"), client=mc)
            if not len(gfm):
                continue
            _, conn = fetch_adjacencies(NC(bodyId=gfm["bodyId"].tolist()), None, client=mc)
            post, _ = fetch_neurons(NC(bodyId=conn["bodyId_post"].unique().tolist()), client=mc)
            conn = conn.merge(post[["bodyId", "type"]], left_on="bodyId_post", right_on="bodyId")
            by_type = conn.groupby("type")["weight"].sum().sort_values(ascending=False)
            out["manc"] = {"dataset": ds, "gf_ids": gfm["bodyId"].tolist(),
                           "gf_to": {k: int(v) for k, v in by_type.head(25).items()}}
            print(f"MANC ({ds}): GF -> {dict(list(out['manc']['gf_to'].items())[:8])}")
            break
        except Exception as e:
            print(f"  aviso: {ds} indisponivel ({e})")
    with open("circuit_population.json", "w") as f:
        json.dump(out, f, indent=1)
    print("salvo circuit_population.json")


if __name__ == "__main__":
    if "COLOQUE" in TOKEN:
        sys.exit("Edite TOKEN no topo do arquivo antes de rodar.")
    main()
