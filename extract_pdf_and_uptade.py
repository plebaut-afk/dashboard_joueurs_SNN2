import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import pandas as pd
from pypdf import PdfReader


# ==============================================================================
# 1. CONFIGURATION PAR DEFAUT (UTILISEE SI AUCUN DOSSIER imports/Jxx N'EST FOURNI)
# ==============================================================================
MATCH_CONFIG = {
    "journee": "J13",
    "import_dir": "imports/J13",
    "pdf_path": "",
    "csv_path": "",
    "xml_path": "",
    "banc_type": "5-3",
    "adversaire_override": None,
    "score_nan_override": None,
    "score_adv_override": None,
    "z22_off_tot_override": None,
    "z22_off_scored_override": None,
    "z22_def_tot_override": None,
    "z22_def_pos_adv_override": None,
}

EXCLUDED_PLAYERS = {"TSUKHISHVILI Dimitri"}

CSV_NAME_MAP = {
    "FLOCH": "FLOCH Youenn", "HOUEL": "HOUEL Romain", "BAGET": "BAGET Paul",
    "PECHIA": "PECHIA d'ORSO Franco", "GALLO": "GALLO Artemy", "NAZET": "NAZET Eliott",
    "TAKULUA": "TAKULUA Sonatané", "ONESIME": "ONESIME Arthur", "OLIVIER": "OLIVIER Victor",
    "BELLETESTE": "BELLETESTE Pierrick", "RAM": "RAM Jack", "MAMFOUMBY": "MAMFOUMBY Edgar",
    "COOPER": "COOPER Oliver", "COCHARD": "COCHARD Lory", "SUVE": "SUVE Soane",
    "PIERRE": "PIERRE Dylan", "MAURY": "MAURY Mikka", "JOHNSON L": "JOHNSON Lewis",
    "DUONG": "DUONG Joseph", "TASSIGNON": "TASSIGNON Pierre-Edouard", "BARRAIS": "BARRAIS Fréderic",
    "SUTA": "SUTA Louis-Marie", "LUCAS": "LUCAS Gabriel", "DANIEL": "DANIEL Antonin",
    "TOKAIBAI": "TOKAIBAI Talatala", "DELBOIS": "DELBOIS Hilan", "BATIBASAGA": "BATIBASAGA Tiko",
    "BOISSINOT": "BOISSINOT Samuel", "DESGRANGE": "DESGRANGE Hugo", "ENGER": "ENGER Gaston",
    "MALABOEUF": "MALABOEUF Fabien", "MOULIN": "MOULIN Sacha", "ROCHE": "ROCHE Samuel",
}


def normalize_poste(val):
    n = int(val)
    mapping = {
        1: 1, 17: 1,
        2: 2, 16: 2,
        3: 3, 18: 3,
        4: 4, 19: 4,
        5: 5,
        6: 6, 20: 6,
        7: 7,
        8: 8,
        9: 9, 21: 9,
        10: 10,
        11: 11,
        12: 12, 22: 12,
        13: 13,
        14: 14,
        15: 15, 23: 15,
    }
    return mapping.get(n, n)


def parse_fr_num(v):
    if pd.isna(v):
        return 0.0
    s = str(v).replace("%", "").replace("\xa0", "").replace(" ", "").replace(",", ".").strip()
    return float(s) if s else 0.0


def match_roster_name(raw_player_str, roster_list):
    cleaned = re.sub(r"^\d+\.\s*", "", str(raw_player_str or "")).strip()
    if not cleaned:
        return ""
    if cleaned in roster_list:
        return cleaned
    tokens = [t for t in cleaned.split() if t]
    for p in roster_list:
        p_tokens = p.split()
        if all(tok in p_tokens for tok in tokens):
            return p
    return cleaned


def parse_techxv_pdf(pdf_path, roster_list):
    reader = PdfReader(pdf_path)
    p1 = reader.pages[0].extract_text() or ""
    p4 = reader.pages[-1].extract_text() or ""

    score_nan = 0
    score_adv = 0
    m_score_nan_first = re.search(r"(?:^|\s)NAN\s+(\d+)\s*-\s*[A-Z]{2,6}\s+(\d+)", p1, re.M)
    m_score_adv_first = re.search(r"(?:^|\s)([A-Z]{2,6})\s+(\d+)\s*-\s*NAN\s+(\d+)", p1, re.M)
    if m_score_nan_first:
        score_nan = int(m_score_nan_first.group(1))
        score_adv = int(m_score_nan_first.group(2))
    elif m_score_adv_first:
        score_adv = int(m_score_adv_first.group(2))
        score_nan = int(m_score_adv_first.group(3))

    adversaire = "Adversaire"
    lines_p1 = [ln.strip() for ln in p1.splitlines() if ln.strip()]
    for idx, ln in enumerate(lines_p1):
        if "Nombre incursion 22m" in ln and idx > 0:
            cand = lines_p1[idx - 1]
            if "Stade Nantais" not in cand:
                adversaire = cand
                break

    z22_off_tot = 0
    z22_off_scored = 0
    z22_def_tot = 0
    z22_def_pos_adv = 0

    m_sn_22 = re.search(
        r"Stade Nantais\s+Nombre incursion 22m\s*:\s*(\d+)\s+Incursion positives\s*:\s*(\d+)",
        p1,
        re.S,
    )
    if m_sn_22:
        z22_off_tot = int(m_sn_22.group(1))
        z22_off_scored = int(m_sn_22.group(2))

    m_adv_22 = re.search(
        r"Nombre incursion 22m\s*:\s*(\d+)\s+Incursion positives\s*:\s*(\d+).*?Stade Nantais",
        p1,
        re.S,
    )
    if m_adv_22:
        z22_def_tot = int(m_adv_22.group(1))
        z22_def_pos_adv = int(m_adv_22.group(2))

    xv = {}
    banc = {}
    for ln in p4.splitlines():
        m_slot = re.match(r"^\s*(\d{1,2})\.\s+([A-Za-zÀ-ÿ\'\-\s]+?)(?:\s+\d|$)", ln.strip())
        if m_slot:
            num = int(m_slot.group(1))
            if 1 <= num <= 23:
                p_name = match_roster_name(m_slot.group(2), roster_list)
                if p_name and p_name not in EXCLUDED_PLAYERS:
                    if num <= 15:
                        xv[str(num)] = p_name
                    else:
                        banc[str(num)] = p_name

    return {
        "adversaire": adversaire,
        "score_nan": score_nan,
        "score_adv": score_adv,
        "z22_off_tot": z22_off_tot,
        "z22_off_scored": z22_off_scored,
        "z22_def_tot": z22_def_tot,
        "z22_def_pos_adv": z22_def_pos_adv,
        "xv": xv,
        "banc": banc,
    }


def parse_xml_dedup(path):
    tree = ET.parse(path)
    root = tree.getroot()
    seen_ids = set()
    rows = []
    for inst in root.findall(".//ALL_INSTANCES/instance"):
        inst_id = int(inst.findtext("ID") or 0)
        if inst_id in seen_ids:
            continue
        seen_ids.add(inst_id)
        d = {
            "id": inst_id,
            "start": float(inst.findtext("start") or 0),
            "end": float(inst.findtext("end") or 0),
            "periode": int(inst.findtext("periode") or 1),
            "code": (inst.findtext("code") or "").strip(),
        }
        labels = {}
        for lbl in inst.findall("label"):
            g = (lbl.findtext("group") or "").strip()
            t = (lbl.findtext("text") or "").strip()
            if g:
                labels.setdefault(g, []).append(t)
        d["labels"] = labels
        rows.append(d)
    return rows


def update_bundle_with_match(bundle, cfg):
    j_code = cfg["journee"]
    all_roster = sorted(set(bundle.get("morpho_by_player", {}).keys()) - EXCLUDED_PLAYERS)
    pdf_data = parse_techxv_pdf(cfg["pdf_path"], all_roster)

    adversaire = cfg.get("adversaire_override") or pdf_data["adversaire"]
    score_nan = int(cfg["score_nan_override"]) if cfg.get("score_nan_override") is not None else pdf_data["score_nan"]
    score_adv = int(cfg["score_adv_override"]) if cfg.get("score_adv_override") is not None else pdf_data["score_adv"]
    z22_off_tot = int(cfg["z22_off_tot_override"]) if cfg.get("z22_off_tot_override") is not None else pdf_data["z22_off_tot"]
    z22_off_scored = int(cfg["z22_off_scored_override"]) if cfg.get("z22_off_scored_override") is not None else pdf_data["z22_off_scored"]
    z22_def_tot = int(cfg["z22_def_tot_override"]) if cfg.get("z22_def_tot_override") is not None else pdf_data["z22_def_tot"]
    z22_def_pos_adv = int(cfg["z22_def_pos_adv_override"]) if cfg.get("z22_def_pos_adv_override") is not None else pdf_data["z22_def_pos_adv"]

    xml_rows = parse_xml_dedup(cfg["xml_path"])
    df = pd.read_csv(cfg["csv_path"], sep=";")
    cols = list(df.columns)
    tps_col = cols[-2]
    poste_col = cols[-1]

    last_poste_by_player = {}
    for j in bundle.get("meta", {}).get("journees", []):
        for r in bundle.get("records_by_j", {}).get(j, []):
            if r.get("joueur") not in EXCLUDED_PLAYERS and r.get("poste"):
                last_poste_by_player[r["joueur"]] = int(r["poste"])

    csv_info = {}
    for _, row in df.iterrows():
        raw_nom = str(row["Nom"]).strip()
        p_name = CSV_NAME_MAP.get(raw_nom, raw_nom)
        if p_name in EXCLUDED_PLAYERS:
            continue
        tps_val = parse_fr_num(row[tps_col])
        poste_raw = parse_fr_num(row[poste_col])
        poste_val = normalize_poste(poste_raw) if poste_raw > 0 else last_poste_by_player.get(p_name, 0)
        csv_info[p_name] = {
            "tps_jeu": tps_val,
            "poste": poste_val,
            "dist_m": round(parse_fr_num(row["Distance (km)"]) * 1000.0, 1),
            "load": round(parse_fr_num(row["Player Load"]), 4),
            "vmax": round(parse_fr_num(row["vMAX"]), 4),
            "m_min": round(parse_fr_num(row["Metres/min"]), 4),
            "hi": round(parse_fr_num(row["Distance HI"]), 1),
            "sprint": round(parse_fr_num(row["Distance sprint"]), 1),
            "dist_vmax": round(parse_fr_num(row["Distance Vmax"]), 1),
            "accel2": round(parse_fr_num(row["Accel +2m/s"]), 1),
            "accel4": round(parse_fr_num(row["Accel +4m/s"]), 1),
            "deccel2": round(parse_fr_num(row["Deccel +2m/s"]), 1),
            "deccel4": round(parse_fr_num(row["Deccel +4m/s"]), 1),
        }

    p_stats = {}
    for p in all_roster:
        c = csv_info.get(p, {})
        p_stats[p] = {
            "joueur": p,
            "poste": c.get("poste", last_poste_by_player.get(p, 0)),
            "tps_jeu": c.get("tps_jeu", 0.0),
            "dist_m": c.get("dist_m", 0.0),
            "load": c.get("load", 0.0),
            "vmax": c.get("vmax", 0.0),
            "m_min": c.get("m_min", 0.0),
            "hi": c.get("hi", 0.0),
            "sprint": c.get("sprint", 0.0),
            "dist_vmax": c.get("dist_vmax", 0.0),
            "accel2": c.get("accel2", 0.0),
            "accel4": c.get("accel4", 0.0),
            "deccel2": c.get("deccel2", 0.0),
            "deccel4": c.get("deccel4", 0.0),
            "saut_tot": 0.0, "saut_ok": 0.0,
            "lanc_tot": 0.0, "lanc_ok": 0.0,
            "contre_tot": 0.0,
            "plaq": 0.0, "plaq_manque": 0.0,
            "defi_tot": 0.0, "defi_gg": 0.0,
            "lutte_tot": 0.0, "lutte_gg": 0.0,
            "jap_tot": 0.0, "jap_pos": 0.0,
            "essais": 0.0, "recup": 0.0, "franch": 0.0,
            "perte": 0.0, "fautes": 0.0, "fautes_melee": 0.0,
            "rucks": 0.0, "pouss": 0.0, "pouss_ok": 0.0, "mauls": 0.0, "sout": 0.0,
            "passes": 0.0, "passes_ok": 0.0, "stop_net": 0.0, "assist_def": 0.0, "saut_off": 0.0,
        }

    passes_by_p = {}
    for x in xml_rows:
        if not x["code"].startswith("Nantes"):
            continue
        evs = x["labels"].get("Evenement", [])
        joueurs = x["labels"].get("Joueur", [])
        c1 = x["labels"].get("Critère 1", [])
        c2 = x["labels"].get("Critère 2", [])
        c4 = x["labels"].get("Critère 4", [])
        qu = x["labels"].get("Qualité", [])
        fa = x["labels"].get("Fin d'action", [])
        eo = x["labels"].get("Evenement d'origine", [])

        for ev in evs:
            for jp in joueurs:
                if jp not in p_stats:
                    continue
                st = p_stats[jp]
                if ev == "Plaquage":
                    st["plaq"] += 1.0
                elif ev == "Plaquage manqué":
                    st["plaq_manque"] += 1.0
                elif ev == "Défi":
                    st["defi_tot"] += 1.0
                    if "Avance" in c1 or "Positif" in qu:
                        st["defi_gg"] += 1.0
                elif ev == "Récupération":
                    st["recup"] += 1.0
                elif ev == "Franchissement":
                    st["franch"] += 1.0
                elif ev == "Perte de balle":
                    st["perte"] += 1.0
                elif ev == "Faute règlement":
                    st["fautes"] += 1.0
                    if "Mêlée" in c4 or "Mêlée" in eo:
                        st["fautes_melee"] += 1.0
                elif ev == "Faute technique":
                    st["fautes"] += 1.0
                elif ev == "Soutien Off":
                    st["sout"] += 1.0
                    if "Ruck" in eo:
                        st["rucks"] += 1.0
                elif ev == "Pousseur":
                    st["pouss"] += 1.0
                    if "Positif" in qu or "Conservation" in fa or "CPP Obtenu" in fa:
                        st["pouss_ok"] += 1.0
                elif ev == "Participant maul":
                    st["mauls"] += 1.0
                elif ev == "Contreur":
                    st["contre_tot"] += 1.0
                elif ev == "Sauteur":
                    st["saut_tot"] += 1.0
                    if "Positif" in qu or "Gagné" in c1 or "Conservation" in fa or "CPP Obtenu" in fa:
                        st["saut_ok"] += 1.0
                elif ev == "Lanceur":
                    st["lanc_tot"] += 1.0
                    if "Pas droit" not in c1 and ("Positif" in qu or "Vert" in c1 or "Conservation" in fa or "CPP Obtenu" in fa):
                        st["lanc_ok"] += 1.0
                elif ev == "Blocage" and "STOP NET" in c1 and "Négatif" not in qu:
                    st["stop_net"] += 1.0
                elif ev == "Assistant" and "Plaquage" in eo:
                    st["assist_def"] += 1.0
                elif ev == "Lutte aérienne":
                    st["lutte_tot"] += 1.0
                    if "Gagné" in c1 or "Positif" in qu:
                        st["lutte_gg"] += 1.0
                elif ev == "Jeu au pied":
                    st["jap_tot"] += 1.0
                    if "Efficace" in c2 or "Positif" in qu:
                        st["jap_pos"] += 1.0
                elif ev == "Points" and "Essai" in c1:
                    st["essais"] += 1.0
                elif ev == "Passe":
                    st["passes"] += 1.0
                    is_pos = "Positif" in qu
                    if is_pos:
                        st["passes_ok"] += 1.0
                    pd_entry = passes_by_p.setdefault(jp, {"tot": 0, "pos": 0, "neu": 0, "neg": 0, "pct_pos": 0.0, "relances": 0})
                    pd_entry["tot"] += 1
                    if is_pos:
                        pd_entry["pos"] += 1
                    elif "Négatif" in qu:
                        pd_entry["neg"] += 1
                    else:
                        pd_entry["neu"] += 1
                    if "Relances" in c2:
                        pd_entry["relances"] += 1

    for jp, pd_entry in passes_by_p.items():
        if pd_entry["tot"] > 0:
            pd_entry["pct_pos"] = round((pd_entry["pos"] / pd_entry["tot"]) * 100.0, 1)

    recs_list = []
    mrecs_list = []
    for p in all_roster:
        st = p_stats[p]
        recs_list.append(dict(st))

        tps = st["tps_jeu"]
        f80 = (80.0 / tps) if tps > 0 else 0.0
        tot_plaq_att = st["plaq"] + st["plaq_manque"]
        pct_plaq_ok = round((st["plaq"] / tot_plaq_att) * 100.0, 1) if tot_plaq_att > 0 else 0.0
        pct_duel_pos = round((st["defi_gg"] / st["defi_tot"]) * 100.0, 1) if st["defi_tot"] > 0 else 0.0
        pct_lutte_gg = round((st["lutte_gg"] / st["lutte_tot"]) * 100.0, 1) if st["lutte_tot"] > 0 else 0.0
        pct_jap_pos = round((st["jap_pos"] / st["jap_tot"]) * 100.0, 1) if st["jap_tot"] > 0 else 0.0
        passes_contrib = 0.0 if int(st["poste"]) == 9 else st["passes"]
        act_tot = st["defi_gg"] + st["plaq"] + st["rucks"] + passes_contrib + st["recup"] + st["franch"] + st["stop_net"] + st["assist_def"]
        act_80 = round(act_tot * f80, 1)
        neg_80 = round((st["perte"] + st["fautes"]) * f80, 2)
        pct_hi = round((st["hi"] / st["dist_m"]) * 100.0, 1) if st["dist_m"] > 0 else 0.0
        actions_cles = int(st["recup"] + st["franch"] + st["essais"])
        interv_def = int(st["plaq"] + st["stop_net"] + st["assist_def"])

        mrecs_list.append({
            "journee": j_code,
            "joueur": p,
            "poste": int(st["poste"]),
            "tps_jeu": st["tps_jeu"],
            "plaq": int(st["plaq"]),
            "plaq_80": round(st["plaq"] * f80, 1),
            "pct_plaq_ok": pct_plaq_ok,
            "defi_gg": int(st["defi_gg"]),
            "defi_tot": int(st["defi_tot"]),
            "pct_duel_pos": pct_duel_pos,
            "recup": int(st["recup"]),
            "franch": int(st["franch"]),
            "essais": int(st["essais"]),
            "actions_cles": actions_cles,
            "rucks": int(st["rucks"]),
            "passes": int(st["passes"]),
            "passes_ok": int(st["passes_ok"]),
            "sout": int(st["sout"]),
            "pouss": int(st["pouss"]),
            "pouss_ok": int(st["pouss_ok"]),
            "fautes": int(st["fautes"]),
            "fautes_melee": int(st["fautes_melee"]),
            "activite_80": act_80,
            "neg_80": neg_80,
            "saut_ok": int(st["saut_ok"]),
            "lanc_ok": int(st["lanc_ok"]),
            "contre_tot": int(st["contre_tot"]),
            "pct_jap_pos": pct_jap_pos,
            "pct_lutte_gg": pct_lutte_gg,
            "dist_m": st["dist_m"],
            "load": st["load"],
            "pct_hi": pct_hi,
            "hi": st["hi"],
            "sprint": st["sprint"],
            "accel2": st["accel2"],
            "accel4": st["accel4"],
            "deccel2": st["deccel2"],
            "deccel4": st["deccel4"],
            "vmax": st["vmax"],
            "m_min": st["m_min"],
            "dist_vmax": st["dist_vmax"],
            "activite_tot": round(act_tot, 1),
            "stop_net": int(st["stop_net"]),
            "assist_def": int(st["assist_def"]),
            "interventions_def": interv_def,
        })

    touches = [x for x in xml_rows if x["code"] == "Nantes - Touche"]
    t_tot = len(touches)
    t_vert = sum(1 for x in touches if "Gagné - Vert" in x["labels"].get("Critère 4", []))
    melees = [x for x in xml_rows if x["code"] == "Nantes - Mêlée"]
    m_tot = len(melees)
    m_vert = sum(1 for x in melees if "Gagné - V" in x["labels"].get("Critère 1", []))
    japs = [x for x in xml_rows if x["code"] == "Nantes - Jeu au pied"]
    j_tot = len(japs)
    j_pos = sum(1 for x in japs if "Efficace" in x["labels"].get("Critère 2", []) or "Positif" in x["labels"].get("Qualité", []))
    franchs = [x for x in xml_rows if x["code"] == "Nantes - Franchissement"]
    f_tot = len(franchs)
    sorties = [x for x in xml_rows if x["code"] in ("Nantes - Coup d'envoi", "Nantes - Renvoi 22m", "Nantes - Renvoi En-but")]
    s_tot = len(sorties)
    s_propre = sum(1 for x in sorties if any("propre" in c.lower() or "ok" in c.lower() for c in x["labels"].get("Critère 5", [])))

    coll = {
        "journee": j_code,
        "adversaire": adversaire,
        "score_nan": score_nan,
        "score_adv": score_adv,
        "z22_off_tot": z22_off_tot,
        "z22_off_scored": z22_off_scored,
        "pct_22m_off": round((z22_off_scored / z22_off_tot) * 100.0, 1) if z22_off_tot > 0 else 0.0,
        "pts_22m": score_nan,
        "pts_par_incursion": round(score_nan / z22_off_tot, 2) if z22_off_tot > 0 else 0.0,
        "z22_def_tot": z22_def_tot,
        "z22_def_pos_adv": z22_def_pos_adv,
        "pct_22m_def": round(((z22_def_tot - z22_def_pos_adv) / z22_def_tot) * 100.0, 1) if z22_def_tot > 0 else 100.0,
        "touches_tot": t_tot,
        "touches_vert": t_vert,
        "pct_touche_vert": round((t_vert / t_tot) * 100.0, 1) if t_tot > 0 else 0.0,
        "melees_tot": m_tot,
        "melees_vert": m_vert,
        "pct_melee_vert": round((m_vert / m_tot) * 100.0, 1) if m_tot > 0 else 0.0,
        "jap_tot": j_tot,
        "jap_pos": j_pos,
        "pct_jap_pos": round((j_pos / j_tot) * 100.0, 1) if j_tot > 0 else 0.0,
        "franch": f_tot,
        "sorties_tot": s_tot,
        "sorties_propre": s_propre,
        "pct_sortie_propre": round((s_propre / s_tot) * 100.0, 1) if s_tot > 0 else 0.0,
    }

    if j_code not in bundle["meta"]["journees"]:
        bundle["meta"]["journees"].append(j_code)
    bundle["records_by_j"][j_code] = recs_list
    bundle["match_records_by_j"][j_code] = mrecs_list
    bundle["collective_by_j"][j_code] = coll
    bundle["passes_by_j"][j_code] = passes_by_p
    bundle["compos_by_j"][j_code] = {
        "banc_type": cfg.get("banc_type", "5-3"),
        "xv": pdf_data["xv"],
        "banc": pdf_data["banc"],
    }


def discover_pending_matches(bundle):
    imports_root = Path("imports")
    existing_j = set(bundle.get("meta", {}).get("journees", []))
    found_configs = []

    if imports_root.exists():
        # Cas 1 : sous-dossiers par journee, ex: imports/J13/
        for sub in sorted(imports_root.iterdir()):
            if sub.is_dir() and not sub.name.startswith("."):
                j_code = sub.name.upper()
                if j_code in existing_j:
                    continue
                pdfs = list(sub.glob("*.pdf"))
                csvs = list(sub.glob("*.csv"))
                xmls = list(sub.glob("*.xml"))
                if pdfs and csvs and xmls:
                    cfg = dict(MATCH_CONFIG)
                    cfg["journee"] = j_code
                    cfg["pdf_path"] = str(pdfs[0])
                    cfg["csv_path"] = str(csvs[0])
                    cfg["xml_path"] = str(xmls[0])
                    found_configs.append(cfg)

        # Cas 2 : fichiers poses directement dans imports/ avec prefixe J13...
        flat_pdfs = {re.match(r"^(J\d+)", f.name, re.I).group(1).upper(): f for f in imports_root.glob("*.pdf") if re.match(r"^(J\d+)", f.name, re.I)}
        flat_csvs = {re.match(r"^(J\d+)", f.name, re.I).group(1).upper(): f for f in imports_root.glob("*.csv") if re.match(r"^(J\d+)", f.name, re.I)}
        flat_xmls = {re.match(r"^(J\d+)", f.name, re.I).group(1).upper(): f for f in imports_root.glob("*.xml") if re.match(r"^(J\d+)", f.name, re.I)}
        for j_code in sorted(set(flat_pdfs) & set(flat_csvs) & set(flat_xmls)):
            if j_code not in existing_j:
                cfg = dict(MATCH_CONFIG)
                cfg["journee"] = j_code
                cfg["pdf_path"] = str(flat_pdfs[j_code])
                cfg["csv_path"] = str(flat_csvs[j_code])
                cfg["xml_path"] = str(flat_xmls[j_code])
                found_configs.append(cfg)

    return found_configs


def main():
    html_path = Path("index.html")
    if not html_path.exists() and Path("Dashboard_Stade_Nantais_v82_Forme_Alignee.html").exists():
        html_path = Path("Dashboard_Stade_Nantais_v82_Forme_Alignee.html")

    html = html_path.read_text(encoding="utf-8")
    m = re.search(r"(<script id=\"nantesBundleData\" type=\"application/json\">)(.*?)(</script>)", html, re.S)
    bundle = json.loads(m.group(2))

    pending = discover_pending_matches(bundle)
    if not pending:
        print("Aucune nouvelle journee detectee dans imports/. Rien a modifier.")
        return

    for cfg in pending:
        print(f"Traitement automatique de {cfg['journee']}...")
        update_bundle_with_match(bundle, cfg)

    new_bundle_json = json.dumps(bundle, ensure_ascii=False)
    new_html = re.sub(
        r"(<script id=\"nantesBundleData\" type=\"application/json\">)(.*?)(</script>)",
        lambda match: match.group(1) + new_bundle_json + match.group(3),
        html,
        count=1,
        flags=re.S,
    )
    html_path.write_text(new_html, encoding="utf-8")
    print(f"Dashboard mis a jour : {html_path}")


if __name__ == "__main__":
    main()
